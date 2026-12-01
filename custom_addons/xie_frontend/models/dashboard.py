from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

CLOSED_STATES = ["1_done", "1_canceled"]
TIMELINE_DAYS_BEFORE = 21
TIMELINE_DAYS_AFTER = 70


class XieDashboard(models.AbstractModel):
    """Penyedia data dasbor (FR-06, FR-08, FR-14).

    Semua query memakai env pengguna (tanpa sudo) sehingga isi dasbor otomatis
    mengikuti hak akses peran masing-masing (FR-01).
    """

    _name = "xie.dashboard"
    _description = "Data Dasbor CV Xie Interior"

    @api.model
    def get_dashboard_data(self, project_id=False, period="all", timeline_by="project"):
        today = fields.Date.context_today(self)
        now = fields.Datetime.now()
        Task = self.env["project.task"]
        project_domain = [("project_id", "=", int(project_id))] if project_id else [("project_id", "!=", False)]
        open_domain = project_domain + [("state", "not in", CLOSED_STATES)]
        # Proyek dibatalkan tidak relevan untuk pemantauan progres (FR-16); proyek terarsip
        # sudah tersaring otomatis karena active=False.
        projects = self.env["project.project"].search(
            [("id", "=", int(project_id))] if project_id else [("xie_status", "!=", "cancelled")],
            order="date_start, name",
        )
        role_labels = dict(self.env["res.users"]._fields["xie_role"].selection)
        return {
            "user": {
                "name": self.env.user.name,
                "role": role_labels.get(self.env.user.xie_role, ""),
                "is_manager": self.env.user.has_group("xie_project.group_designer_supervisor"),
            },
            "today": fields.Date.to_string(today),
            "project_options": [
                {"id": p.id, "name": p.name} for p in self.env["project.project"].search([], order="name")
            ],
            "kpis": {
                "projects": len(projects),
                "open_tasks": Task.search_count(open_domain),
                "late_tasks": Task.search_count(open_domain + [("date_deadline", "<", now)]),
                "soon_tasks": Task.search_count(open_domain + [
                    ("date_deadline", ">=", now), ("date_deadline", "<", now + timedelta(days=3)),
                ]),
                "need_revision": Task.search_count(open_domain + [("xie_approval_state", "=", "revision")]),
                "documents": self.env["xie.document"].search_count(
                    [("project_id", "=", int(project_id))] if project_id else []
                ),
            },
            "stages": self._xie_stage_summary(open_domain),
            "states": self._xie_state_summary(project_domain),
            "projects": self._xie_project_summary(projects, now),
            "late_tasks": self._xie_late_tasks(open_domain, now),
            "workload": self._xie_workload(project_domain, period, today, now),
            "timeline": self._xie_timeline(projects, project_domain, timeline_by, today),
            "recent_documents": self._xie_recent_documents(project_id),
        }

    def _xie_stage_summary(self, open_domain):
        groups = self.env["project.task"]._read_group(open_domain, ["stage_id"], ["__count"])
        merged = {}
        for stage, count in groups:
            key = stage.name or "Tanpa Tahap"
            entry = merged.setdefault(key, {"name": key, "count": 0, "sequence": stage.sequence or 0})
            entry["count"] += count
        return sorted(merged.values(), key=lambda s: s["sequence"])

    def _xie_state_summary(self, project_domain):
        labels = dict(self.env["project.task"]._fields["state"]._description_selection(self.env))
        groups = self.env["project.task"]._read_group(project_domain, ["state"], ["__count"])
        return [{"key": state, "name": labels.get(state, state), "count": count} for state, count in groups]

    def _xie_project_summary(self, projects, now):
        Task = self.env["project.task"]
        data = Task._read_group(
            [("project_id", "in", projects.ids), ("state", "!=", "1_canceled")],
            ["project_id", "state"], ["__count"],
        )
        late = dict(Task._read_group(
            [("project_id", "in", projects.ids), ("state", "not in", CLOSED_STATES),
             ("date_deadline", "<", now)],
            ["project_id"], ["__count"],
        ))
        totals, done = {}, {}
        for project, state, count in data:
            totals[project] = totals.get(project, 0) + count
            if state == "1_done":
                done[project] = done.get(project, 0) + count
        result = []
        for project in projects:
            total = totals.get(project, 0)
            result.append({
                "id": project.id,
                "name": project.name,
                "client": project.partner_id.name or "",
                "manager": project.user_id.name or "",
                "total": total,
                "done": done.get(project, 0),
                "late": late.get(project, 0),
                "progress": round(100.0 * done.get(project, 0) / total) if total else 0,
                "date_start": fields.Date.to_string(project.date_start) if project.date_start else False,
                "date_end": fields.Date.to_string(project.date) if project.date else False,
                "material_status": project.xie_material_status or "",
            })
        return result

    def _xie_late_tasks(self, open_domain, now):
        tasks = self.env["project.task"].search(
            open_domain + [("date_deadline", "<", now)], order="date_deadline", limit=8
        )
        return [{
            "id": t.id,
            "name": t.name,
            "project": t.project_id.name,
            "deadline": fields.Date.to_string(fields.Date.context_today(t, t.date_deadline)),
            "days_late": -t.xie_days_left,
            "assignees": ", ".join(t.user_ids.mapped("name")),
            "stage": t.stage_id.name or "",
        } for t in tasks]

    def _xie_workload(self, project_domain, period, today, now):
        domain = list(project_domain)
        if period == "month":
            start = today.replace(day=1)
            domain += [("date_deadline", ">=", start), ("date_deadline", "<", start + relativedelta(months=1))]
        elif period == "last30":
            domain += [("date_deadline", ">=", today - timedelta(days=30)),
                       ("date_deadline", "<", today + timedelta(days=1))]
        members = self.env["res.users"].search([("xie_role", "=", "design_team")], order="name")
        tasks = self.env["project.task"].search(domain + [("user_ids", "in", members.ids)])
        rows = {u.id: {"id": u.id, "name": u.name, "active": 0, "done": 0, "late": 0} for u in members}
        for task in tasks:
            is_late = task.state not in CLOSED_STATES and task.date_deadline and task.date_deadline < now
            for user in task.user_ids.filtered(lambda u: u.id in rows):
                row = rows[user.id]
                if task.state == "1_done":
                    row["done"] += 1
                elif task.state != "1_canceled":
                    row["active"] += 1
                if is_late:
                    row["late"] += 1
        return sorted(rows.values(), key=lambda r: (-r["active"], r["name"]))

    def _xie_timeline(self, projects, project_domain, timeline_by, today):
        window_start = today - timedelta(days=TIMELINE_DAYS_BEFORE)
        window_end = today + timedelta(days=TIMELINE_DAYS_AFTER)

        def status(start, end, closed=False):
            if closed:
                return "done"
            if end and end < today:
                return "late"
            if start and start > today:
                return "upcoming"
            return "running"

        def overlaps(start, end):
            return start and end and start <= window_end and end >= window_start

        groups = []
        if timeline_by == "project":
            items = []
            for project in projects:
                start, end = project.date_start, project.date
                if not overlaps(start, end):
                    continue
                items.append({
                    "id": project.id, "model": "project.project", "label": project.name,
                    "sub": project.partner_id.name or "", "start": fields.Date.to_string(start),
                    "end": fields.Date.to_string(end), "status": status(start, end),
                })
            groups.append({"label": "Proyek", "items": items})
        else:
            tasks = self.env["project.task"].search(
                project_domain + [("state", "!=", "1_canceled"), ("xie_plan_start", "<=", window_end),
                                  ("xie_plan_end", ">=", window_start)],
                order="xie_plan_start",
            )
            buckets = {}
            for task in tasks:
                keys = ([u.name for u in task.user_ids] or ["Belum Ditugaskan"]) if timeline_by == "user" \
                    else [task.project_id.name]
                item = {
                    "id": task.id, "model": "project.task", "label": task.name,
                    "sub": task.project_id.name if timeline_by == "user" else ", ".join(task.user_ids.mapped("name")),
                    "start": fields.Date.to_string(task.xie_plan_start),
                    "end": fields.Date.to_string(task.xie_plan_end),
                    "status": status(task.xie_plan_start, task.xie_plan_end, task.state == "1_done"),
                }
                for key in keys:
                    buckets.setdefault(key, []).append(item)
            groups = [{"label": key, "items": items} for key, items in sorted(buckets.items())]
        return {
            "start": fields.Date.to_string(window_start),
            "end": fields.Date.to_string(window_end),
            "today": fields.Date.to_string(today),
            "groups": groups,
        }

    def _xie_recent_documents(self, project_id):
        domain = [("project_id", "=", int(project_id))] if project_id else []
        docs = self.env["xie.document"].search(domain, order="create_date desc, id desc", limit=6)
        return [{
            "id": d.id,
            "name": d.name,
            "kind": d.file_kind,
            "folder": d.folder_id.name,
            "owner": d.owner_id.name or "",
            "date": fields.Date.to_string(fields.Date.context_today(d, d.create_date)),
            "version": d.version_no,
        } for d in docs]
