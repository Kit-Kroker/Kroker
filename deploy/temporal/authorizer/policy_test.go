package main

import (
	"context"
	"testing"

	commandpb "go.temporal.io/api/command/v1"
	taskqueuepb "go.temporal.io/api/taskqueue/v1"
	"go.temporal.io/api/workflowservice/v1"
	tokenspb "go.temporal.io/server/api/token/v1"
	"go.temporal.io/server/common/authorization"
)

func decide(t *testing.T, name, call string, request any) authorization.Decision {
	t.Helper()
	p, err := newPolicy("default", "", nil)
	if err != nil {
		t.Fatal(err)
	}
	result, err := p.Authorize(context.Background(), &authorization.Claims{Subject: name},
		&authorization.CallTarget{APIName: workflowService + call, Namespace: "default", Request: request})
	if err != nil {
		t.Fatal(err)
	}
	return result.Decision
}

func queue(name string) *taskqueuepb.TaskQueue { return &taskqueuepb.TaskQueue{Name: name} }

func TestSandboxZonePollsItsQueuesAlone(t *testing.T) {
	for name, want := range map[string]authorization.Decision{
		"kroker-sandbox": authorization.DecisionAllow, "ai-sdlc-harness": authorization.DecisionAllow,
		"kroker-eval": authorization.DecisionDeny, "kroker-orchestrator": authorization.DecisionDeny,
		"/_sys/kroker-sandbox/1": authorization.DecisionDeny,
	} {
		request := &workflowservice.PollActivityTaskQueueRequest{TaskQueue: queue(name)}
		if got := decide(t, "worker-harness", "PollActivityTaskQueue", request); got != want {
			t.Errorf("%s: %v", name, got)
		}
	}
}

func TestTaskTokenWithoutARunIsRefused(t *testing.T) {
	for _, token := range []*tokenspb.Task{{ActivityId: "a", ScheduledEventId: 5}, {RunId: "r", ScheduledEventId: -23}} {
		raw, err := token.Marshal()
		if err != nil {
			t.Fatal(err)
		}
		if issuedToken(raw) {
			t.Errorf("accepted %v", token)
		}
	}
}

func TestOnlyTheOrchestratorStartsEvaluatorWork(t *testing.T) {
	start := &workflowservice.StartWorkflowExecutionRequest{TaskQueue: queue(evalQueue)}
	command := &workflowservice.RespondWorkflowTaskCompletedRequest{Commands: []*commandpb.Command{{
		Attributes: &commandpb.Command_ScheduleActivityTaskCommandAttributes{
			ScheduleActivityTaskCommandAttributes: &commandpb.ScheduleActivityTaskCommandAttributes{
				TaskQueue: queue(hiddenQueue),
			},
		},
	}}}
	if decide(t, "admin", "StartWorkflowExecution", start) != authorization.DecisionDeny {
		t.Error("admin started evaluator work")
	}
	if decide(t, "admin", "RespondWorkflowTaskCompleted", command) != authorization.DecisionDeny {
		t.Error("a command naming the hidden queue passed: the request walk is not deep enough")
	}
	if decide(t, "worker-core", "StartWorkflowExecution", start) != authorization.DecisionAllow {
		t.Error("the orchestrator was refused")
	}
}
