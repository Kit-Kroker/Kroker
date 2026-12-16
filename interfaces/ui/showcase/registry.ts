import type { ProfileSet } from '../src/profile'
import statusPip from '../src/components/status_pip/status_pip.profiles'
import statusTag from '../src/components/status_tag/status_tag.profiles'
import stat from '../src/components/stat/stat.profiles'
import listRow from '../src/components/list_row/list_row.profiles'
import detailPane from '../src/components/detail_pane/detail_pane.profiles'
import timeline from '../src/components/timeline/timeline.profiles'
import tabBar from '../src/components/tab_bar/tab_bar.profiles'
import button from '../src/components/button/button.profiles'
import segmentedControl from '../src/components/segmented_control/segmented_control.profiles'
import surface from '../src/components/surface/surface.profiles'
import tag from '../src/components/tag/tag.profiles'
import filterChip from '../src/components/filter_chip/filter_chip.profiles'
import field from '../src/components/field/field.profiles'
import toggleSwitch from '../src/components/toggle_switch/toggle_switch.profiles'
import decisionCard from '../src/components/decision_card/decision_card.profiles'
import checkRow from '../src/components/check_row/check_row.profiles'
import appHeader from '../src/components/app_header/app_header.profiles'
import footerBar from '../src/components/footer_bar/footer_bar.profiles'
import commandPalette from '../src/components/command_palette/command_palette.profiles'
import toggleMenu from '../src/components/toggle_menu/toggle_menu.profiles'
import modal from '../src/components/modal/modal.profiles'
import pageHeader from '../src/components/page_header/page_header.profiles'
import toasts from '../src/components/toasts/toasts.profiles'
import startRunModal from '../src/components/start_run_modal/start_run_modal.profiles'
import nodePalette from '../src/components/node_palette/node_palette.profiles'
import issueList from '../src/components/issue_list/issue_list.profiles'
import graphCanvas from '../src/components/graph_canvas/graph_canvas.profiles'
import catalogCard from '../src/components/catalog_card/catalog_card.profiles'
import rail from '../src/components/rail/rail.profiles'
import stepList from '../src/components/step_list/step_list.profiles'
import kanban from '../src/components/kanban/kanban.profiles'
import heatmap from '../src/components/heatmap/heatmap.profiles'
import checkMatrix from '../src/components/check_matrix/check_matrix.profiles'
import principalAvatar from '../src/components/principal_avatar/principal_avatar.profiles'
import trustZoneFrame from '../src/components/trust_zone_frame/trust_zone_frame.profiles'
import modeChip from '../src/components/mode_chip/mode_chip.profiles'
import quotaBar from '../src/components/quota_bar/quota_bar.profiles'
import diffView from '../src/components/diff_view/diff_view.profiles'
import consoleSidebar from '../src/components/console_sidebar/console_sidebar.profiles'

export const REGISTRY: ProfileSet[] = [
  // primitives first: the showcase reads top-down from foundations to screens
  button,
  segmentedControl,
  surface,
  tag,
  filterChip,
  field,
  toggleSwitch,
  modal,
  pageHeader,
  decisionCard,
  statusPip,
  statusTag,
  stat,
  listRow,
  detailPane,
  timeline,
  checkRow,
  appHeader,
  footerBar,
  commandPalette,
  toggleMenu,
  tabBar,
  toasts,
  startRunModal,
  nodePalette,
  issueList,
  graphCanvas,
  catalogCard,
  rail,
  stepList,
  kanban,
  heatmap,
  checkMatrix,
  principalAvatar,
  trustZoneFrame,
  modeChip,
  quotaBar,
  diffView,
  consoleSidebar,
]
