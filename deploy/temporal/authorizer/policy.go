package main

// Who may do what (027 T216). The principal is the client certificate's common name and nothing
// else; a name that is not here, or no certificate, gets nothing but the health check.

import (
	"context"
	"fmt"
	"regexp"
	"strings"

	"google.golang.org/protobuf/proto"
	"google.golang.org/protobuf/reflect/protopath"
	"google.golang.org/protobuf/reflect/protorange"

	taskqueuepb "go.temporal.io/api/taskqueue/v1"
	"go.temporal.io/api/workflowservice/v1"
	tokenspb "go.temporal.io/server/api/token/v1"
	"go.temporal.io/server/common/authorization"
	"go.temporal.io/server/common/log"
)

const (
	workflowService = "/temporal.api.workflowservice.v1.WorkflowService/"
	operatorService = "/temporal.api.operatorservice.v1.OperatorService/"
	healthService   = "/grpc.health.v1.Health/"

	sandboxQueue        = "kroker-sandbox"
	evalQueue           = "kroker-eval"
	hiddenQueue         = "kroker-hidden"
	defaultHarnessQueue = "ai-sdlc-harness"
)

// The queues of the system zone and of the orchestrator's side: none may be named as the old
// harness queue, which the sandbox zone polls.
var systemQueues = map[string]bool{
	"kroker-orchestrator": true, "kroker-light": true, "kroker-llm": true, "kroker-memory": true,
	"kroker-repo-read": true,
	evalQueue:          true, hiddenQueue: true, "ai-sdlc": true,
}

var queueName = regexp.MustCompile(`^[A-Za-z0-9._-]{1,200}$`)

// certificateNames maps a connection to its certificate's common name.
type certificateNames struct{}

func (certificateNames) GetClaims(info *authorization.AuthInfo) (*authorization.Claims, error) {
	if info.TLSSubject == nil {
		return &authorization.Claims{}, nil
	}
	return &authorization.Claims{Subject: info.TLSSubject.CommonName}, nil
}

type policy struct {
	namespace    string
	harnessQueue string
	logger       log.Logger
}

func newPolicy(namespace, harnessQueue string, logger log.Logger) (*policy, error) {
	if namespace == "" {
		namespace = "default"
	}
	if harnessQueue == "" {
		harnessQueue = defaultHarnessQueue
	}
	if !queueName.MatchString(harnessQueue) || systemQueues[harnessQueue] {
		return nil, fmt.Errorf("KROKER_HARNESS_QUEUE %q is not a queue the sandbox zone may poll", harnessQueue)
	}
	return &policy{namespace: namespace, harnessQueue: harnessQueue, logger: logger}, nil
}

// Authorize implements authorization.Authorizer.
func (p *policy) Authorize(
	_ context.Context, caller *authorization.Claims, target *authorization.CallTarget,
) (authorization.Result, error) {
	allow := authorization.Result{Decision: authorization.DecisionAllow}
	if strings.HasPrefix(target.APIName, healthService) {
		return allow, nil
	}
	name := ""
	if caller != nil {
		name = caller.Subject
	}
	if p.allows(name, target) {
		return allow, nil
	}
	refusal := fmt.Sprintf("refused: certificate %q, call %q, namespace %q, queue %q",
		name, target.APIName, target.Namespace, strings.Join(queuesIn(target.Request), ","))
	if p.logger != nil {
		p.logger.Warn(refusal)
	}
	return authorization.Result{Decision: authorization.DecisionDeny, Reason: refusal}, nil
}

func (p *policy) allows(name string, target *authorization.CallTarget) bool {
	api := target.APIName
	switch name {
	case "temporal": // internode, and the server's own workers
		return true
	case "admin": // the operator; only the orchestrator starts evaluator work
		return !startsEvaluatorWork(target)
	}

	call, isWorkflow := strings.CutPrefix(api, workflowService)
	operator, isOperator := strings.CutPrefix(api, operatorService)
	if !isWorkflow && !isOperator {
		return false
	}
	if isWorkflow && (call == "GetSystemInfo" || call == "GetClusterInfo") {
		switch name {
		case "worker-core", "temporal-namespace", "temporal-setup", "worker-harness", "worker-eval", "worker-hidden":
			return true
		}
		return false
	}
	if target.Namespace != p.namespace {
		return false
	}

	switch name {
	case "worker-core": // the orchestrator
		return isWorkflow || operator == "ListSearchAttributes"
	case "temporal-namespace":
		return call == "DescribeNamespace" || call == "RegisterNamespace" || call == "UpdateNamespace" ||
			operator == "ListSearchAttributes"
	case "temporal-setup":
		return call == "DescribeNamespace" || operator == "ListSearchAttributes" || operator == "AddSearchAttributes"
	case "worker-harness": // the sandbox zone
		return isWorkflow && (call == "CountWorkflowExecutions" ||
			activityWorker(call, target.Request, sandboxQueue, p.harnessQueue))
	case "worker-eval":
		return isWorkflow && activityWorker(call, target.Request, evalQueue)
	case "worker-hidden":
		return isWorkflow && activityWorker(call, target.Request, hiddenQueue)
	}
	return false
}

// activityWorker is everything a worker that runs activities, and no workflow, asks for. No call
// here schedules anything, and none names another activity than the one it was handed.
func activityWorker(call string, request any, queues ...string) bool {
	allowed := func(queue string) bool {
		for _, q := range queues {
			if q == queue {
				return true
			}
		}
		return false
	}
	switch call {
	case "DescribeNamespace", "RecordWorkerHeartbeat":
		return true
	case "ShutdownWorker":
		r, ok := request.(*workflowservice.ShutdownWorkerRequest)
		return ok && (r.GetTaskQueue() == "" || allowed(r.GetTaskQueue()))
	case "PollActivityTaskQueue":
		r, ok := request.(*workflowservice.PollActivityTaskQueueRequest)
		return ok && allowed(r.GetTaskQueue().GetName())
	case "RecordActivityTaskHeartbeat", "RespondActivityTaskCompleted",
		"RespondActivityTaskFailed", "RespondActivityTaskCanceled":
		r, ok := request.(interface{ GetTaskToken() []byte })
		return ok && issuedToken(r.GetTaskToken())
	}
	return false
}

// issuedToken refuses a token made to look like a ById call. A task token is not signed, and one
// with no run or no scheduled event names an activity by its id in whatever run is current. Bytes
// that are no token at all pass: the server rejects them itself.
func issuedToken(raw []byte) bool {
	var token tokenspb.Task
	if err := token.Unmarshal(raw); err != nil {
		return true
	}
	return token.GetRunId() != "" && token.GetScheduledEventId() > 0
}

// queuesIn lists every task queue a request names, at any depth: a start, a schedule's action and a
// workflow task's commands alike.
func queuesIn(request any) []string {
	message, ok := request.(proto.Message)
	if !ok || message == nil || !message.ProtoReflect().IsValid() {
		return nil
	}
	var names []string
	_ = protorange.Range(message.ProtoReflect(), func(v protopath.Values) error {
		if m, ok := v.Index(-1).Value.Interface().(interface{ Interface() proto.Message }); ok {
			if queue, ok := m.Interface().(*taskqueuepb.TaskQueue); ok {
				names = append(names, queue.GetName())
			}
		}
		return nil
	})
	return names
}

func startsEvaluatorWork(target *authorization.CallTarget) bool {
	call := target.APIName[strings.LastIndex(target.APIName, "/")+1:]
	for _, read := range []string{"Poll", "Describe", "List", "Get", "Count"} {
		if strings.HasPrefix(call, read) {
			return false
		}
	}
	for _, queue := range queuesIn(target.Request) {
		if queue == evalQueue || queue == hiddenQueue {
			return true
		}
	}
	return false
}
