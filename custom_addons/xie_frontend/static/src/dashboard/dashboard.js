/** @odoo-module **/

import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

const DAY = 86400000;
const RING = 2 * Math.PI * 22;
const CLOSED = ["1_done", "1_canceled"];
const parseDate = (value) => new Date(`${value}T00:00:00`);

export class XieDashboard extends Component {
    static template = "xie_frontend.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({
            data: null,
            projectId: false,
            period: "all",
            timelineBy: "project",
            loading: true,
        });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("xie.dashboard", "get_dashboard_data", [], {
            project_id: this.state.projectId || false,
            period: this.state.period,
            timeline_by: this.state.timelineBy,
        });
        this.state.loading = false;
    }

    async onProjectChange(ev) {
        this.state.projectId = parseInt(ev.target.value) || false;
        await this.load();
    }

    async setPeriod(period) {
        this.state.period = period;
        await this.load();
    }

    async setTimelineBy(mode) {
        this.state.timelineBy = mode;
        await this.load();
    }

    // ------------------------------------------------------------------
    // Tampilan
    // ------------------------------------------------------------------
    get greeting() {
        const hour = new Date().getHours();
        if (hour < 11) {
            return "Selamat pagi";
        }
        if (hour < 15) {
            return "Selamat siang";
        }
        return hour < 18 ? "Selamat sore" : "Selamat malam";
    }

    get todayLabel() {
        return new Date().toLocaleDateString("id-ID", {
            weekday: "long", day: "numeric", month: "long", year: "numeric",
        });
    }

    get stageMax() {
        return Math.max(1, ...this.state.data.stages.map((s) => s.count));
    }

    get stateTotal() {
        return this.state.data.states.reduce((sum, s) => sum + s.count, 0) || 1;
    }

    fmtDate(value) {
        return value ? parseDate(value).toLocaleDateString("id-ID", { day: "numeric", month: "short" }) : "–";
    }

    ringDash(progress) {
        return `${(progress / 100) * RING} ${RING}`;
    }

    stateClass(key) {
        return {
            "1_done": "done",
            "1_canceled": "canceled",
            "02_changes_requested": "revision",
            "03_approved": "approved",
            "04_waiting_normal": "waiting",
        }[key] || "progress";
    }

    kindIcon(kind) {
        return {
            image: "fa-picture-o", pdf: "fa-file-pdf-o", cad: "fa-cube", spreadsheet: "fa-file-excel-o",
            document: "fa-file-word-o", presentation: "fa-file-powerpoint-o", archive: "fa-file-archive-o",
            video: "fa-file-video-o",
        }[kind] || "fa-file-o";
    }

    // Linimasa: posisi batang dalam persen terhadap jendela waktu.
    get timelineSpan() {
        const tl = this.state.data.timeline;
        const start = parseDate(tl.start);
        return { start, days: (parseDate(tl.end) - start) / DAY + 1 };
    }

    barStyle(item) {
        const { start, days } = this.timelineSpan;
        const from = Math.max(0, (parseDate(item.start) - start) / DAY);
        const to = Math.min(days, (parseDate(item.end) - start) / DAY + 1);
        return `left:${(from / days) * 100}%;width:${Math.max(1.5, ((to - from) / days) * 100)}%`;
    }

    get todayStyle() {
        const { start, days } = this.timelineSpan;
        return `left:${((parseDate(this.state.data.timeline.today) - start) / DAY / days) * 100}%`;
    }

    get timelineTicks() {
        const { start, days } = this.timelineSpan;
        const ticks = [];
        const cursor = new Date(start);
        cursor.setDate(1);
        cursor.setMonth(cursor.getMonth() + 1);
        while ((cursor - start) / DAY < days) {
            ticks.push({
                key: cursor.toISOString(),
                label: cursor.toLocaleDateString("id-ID", { month: "short", year: "2-digit" }),
                style: `left:${((cursor - start) / DAY / days) * 100}%`,
            });
            cursor.setMonth(cursor.getMonth() + 1);
        }
        return ticks;
    }

    get timelineEmpty() {
        return !this.state.data.timeline.groups.some((g) => g.items.length);
    }

    // ------------------------------------------------------------------
    // Navigasi
    // ------------------------------------------------------------------
    projectDomain() {
        return this.state.projectId ? [["project_id", "=", this.state.projectId]] : [["project_id", "!=", false]];
    }

    openRecord(model, id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            res_id: id,
            views: [[false, "form"]],
        });
    }

    openTasks(name, extraDomain = []) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: "project.task",
            views: [[false, "list"], [false, "kanban"], [false, "form"]],
            domain: [...this.projectDomain(), ...extraDomain],
        });
    }

    openKpi(kind) {
        const now = new Date();
        const iso = (d) => d.toISOString().slice(0, 19).replace("T", " ");
        const open = [["state", "not in", CLOSED]];
        const soonLimit = new Date(now.getTime() + 3 * DAY);
        const map = {
            open: ["Tugas Aktif", open],
            late: ["Tugas Terlambat", [...open, ["date_deadline", "<", iso(now)]]],
            soon: ["Mendekati Tenggat", [...open, ["date_deadline", ">=", iso(now)], ["date_deadline", "<", iso(soonLimit)]]],
            revision: ["Perlu Revisi", [...open, ["xie_approval_state", "=", "revision"]]],
        };
        if (kind === "projects") {
            return this.action.doAction("project.open_view_project_all");
        }
        if (kind === "documents") {
            return this.action.doAction("xie_documents.xie_document_action");
        }
        const [name, domain] = map[kind];
        this.openTasks(name, domain);
    }

    openWorkload(userId, kind) {
        const domain = [["user_ids", "in", [userId]]];
        if (kind === "done") {
            domain.push(["state", "=", "1_done"]);
        } else {
            domain.push(["state", "not in", CLOSED]);
        }
        this.openTasks("Beban Kerja", domain);
    }

    openAction(xmlid) {
        this.action.doAction(xmlid);
    }
}

registry.category("actions").add("xie_dashboard", XieDashboard);
