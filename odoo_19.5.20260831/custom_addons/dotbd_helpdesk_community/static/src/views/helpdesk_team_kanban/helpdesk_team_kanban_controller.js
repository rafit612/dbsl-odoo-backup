import { KanbanController } from "@web/views/kanban/kanban_controller";
import { HelpdeskTeamDashboard } from "@dotbd_helpdesk_community/components/helpdesk_team_dashboard/helpdesk_team_dashboard";

export class HelpdeskTeamKanbanController extends KanbanController {
    static template = "dotbd_helpdesk_community.HelpdeskTeamKanbanView";
    static components = {
        ...KanbanController.components,
        HelpdeskTeamDashboard,
    };
}
