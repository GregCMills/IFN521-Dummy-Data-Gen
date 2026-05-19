from __future__ import annotations

import json
import tempfile
from typing import Any

from nicegui import app, ui

from src.models.response import PersonaRecord
from src.pipeline import _extract_survey_records, generate_csv_content, generate_subjects_csv, run_study_core
from src.web.auth import is_authenticated
from src.web.pages.editors import build_demographics_editor, build_survey_editor
from src.web.pages.heart_rate import build_heart_rate_tab
from src.web.state import SessionState


@ui.page("/")
async def dashboard():
    ui.dark_mode(True)
    ui.query('body').style('background-color: #0f172a;')

    if not is_authenticated(app.storage.user):
        ui.navigate.to("/login")
        return

    state_data = app.storage.user.get("state")
    if state_data:
        state = SessionState.from_dict(state_data)
    else:
        state = SessionState.get_defaults()
        app.storage.user["state"] = state.to_dict()

    def save_state():
        app.storage.user["state"] = state.to_dict()

    # --- Sidebar Drawer ---
    with ui.left_drawer(value=True).classes("bg-slate-900 border-r border-slate-800 p-0 flex flex-col") as drawer:
        with ui.column().classes("w-full p-6 items-center border-b border-slate-800"):
            ui.icon("analytics", size="2.5rem").classes("text-indigo-400")
            ui.label("Survey Gen").classes("text-xl font-bold tracking-tight text-white mt-2")
            ui.label("v1.0.0").classes("text-xs text-slate-500 font-mono")

        with ui.column().classes("w-full p-4 gap-1 flex-grow"):
            def nav_item(label: str, icon: str, target: str):
                return ui.button(label, icon=icon, on_click=lambda: panels.set_value(target)) \
                    .props('flat align=left').classes('w-full text-slate-300 hover:text-white hover:bg-slate-800 rounded-lg py-3 px-4 capitalize')

            nav_item("Simulate", "play_circle", "simulate")
            nav_item("Surveys", "quiz", "surveys")
            nav_item("Demographics", "groups", "demographics")
            nav_item("Heart Rate", "favorite", "heart_rate")
            nav_item("Results", "table_view", "results")
            nav_item("Analytics", "bar_chart", "analytics")

        with ui.column().classes("w-full p-4 gap-2 border-t border-slate-800"):
            ui.label("Storage").classes("text-xs font-bold text-slate-500 uppercase px-4 mb-1")
            
            with ui.row().classes("w-full px-4 items-center gap-2"):
                ui.button(icon="cloud_upload", on_click=lambda: upload_dialog.open()).props('flat dense').classes('text-slate-400 hover:text-indigo-400')
                ui.button(icon="cloud_download", on_click=lambda: _handle_download(state)).props('flat dense').classes('text-slate-400 hover:text-indigo-400')
                ui.button(icon="restart_alt", on_click=_handle_reset).props('flat dense').classes('text-slate-400 hover:text-amber-400')
                ui.space()
                ui.button(icon="logout", on_click=_logout).props('flat dense').classes('text-slate-400 hover:text-rose-400')

    # --- Header ---
    with ui.header().classes("bg-slate-900/50 backdrop-blur-md border-b border-slate-800 text-white p-4 justify-between items-center"):
        with ui.row().classes("items-center gap-4"):
            ui.button(on_click=lambda: drawer.toggle(), icon="menu").props("flat color=white")
            ui.label(state.study.get("title", "Survey Data Generator")).classes("text-lg font-medium")
        
        with ui.row().classes("items-center gap-2"):
            ui.badge("Ready", color="emerald-500").classes("px-2 py-1 text-xs font-bold")

    # --- Main Content ---
    with ui.column().classes("w-full max-w-6xl mx-auto p-6 gap-6"):
        with ui.tab_panels(value="simulate").classes("bg-transparent w-full") as panels:
            
            # --- Simulate Tab ---
            with ui.tab_panel("simulate"):
                with ui.column().classes("w-full gap-6"):
                    with ui.row().classes("w-full items-stretch gap-6"):
                        # Execution Card
                        with ui.card().classes("flex-1 p-6 bg-slate-800/50 border border-slate-700 shadow-xl rounded-2xl"):
                            ui.label("Simulation Hub").classes("text-xl font-bold text-white mb-4")
                            
                            with ui.column().classes("w-full gap-4"):
                                with ui.row().classes("w-full items-center p-4 bg-slate-900/50 rounded-xl border border-slate-700/50"):
                                    ui.icon("description", size="2rem").classes("text-indigo-400")
                                    with ui.column().classes("gap-0"):
                                        ui.label("Active Study").classes("text-xs text-slate-500 uppercase font-bold")
                                        ui.label(state.study.get("title", "No Title")).classes("text-md font-medium text-white")
                                
                                generate_btn = ui.button("Start Simulation", icon="rocket_launch", on_click=lambda: handle_generate()) \
                                    .props('unelevated color=indigo-6').classes('w-full h-14 text-lg font-bold rounded-xl shadow-lg shadow-indigo-500/20')

                        # Config Summary Card
                        with ui.card().classes("w-80 p-6 bg-slate-800/50 border border-slate-700 shadow-xl rounded-2xl"):
                            ui.label("Quick Config").classes("text-lg font-bold text-white mb-4")
                            
                            def update_setting(key, val):
                                state.settings[key] = val
                                save_state()

                            ui.number("Persona Count", value=state.settings.get("count", 50), on_change=lambda e: update_setting("count", int(e.value))) \
                                .props('outlined dense').classes('w-full mb-2')
                            ui.select({"google/gemini-3-flash-preview": "Gemini 3 Flash", "openai/gpt-4o-mini": "GPT-4o Mini"}, 
                                      value=state.settings.get("model"), on_change=lambda e: update_setting("model", e.value), label="Model") \
                                .props('outlined dense').classes('w-full')
                            
                            with ui.expansion("Advanced Settings").classes("w-full text-slate-400"):
                                ui.number("Temperature", value=state.settings.get("temperature", 1.0), step=0.1, on_change=lambda e: update_setting("temperature", e.value)) \
                                    .props('outlined dense').classes('w-full mt-2')
                                ui.number("Concurrency", value=state.settings.get("concurrency", 10), on_change=lambda e: update_setting("concurrency", int(e.value))) \
                                    .props('outlined dense').classes('w-full mt-2')

                    # Progress Section
                    progress_section = ui.card().classes("w-full p-6 bg-slate-800/50 border border-slate-700 rounded-2xl").style("display:none;")
                    with progress_section:
                        with ui.row().classes("w-full items-center justify-between mb-4"):
                            ui.label("Processing...").classes("text-lg font-bold text-white")
                            status_label = ui.label("0/0").classes("text-indigo-400 font-mono")
                        
                        progress_bar = ui.linear_progress(value=0, show_value=False).props('rounded height=12px color=indigo-5').classes("w-full")
                        
                        with ui.expansion("View Logs", icon="terminal").classes("w-full mt-4 text-slate-400 border border-slate-700/50 rounded-xl overflow-hidden"):
                            log_output = ui.log(max_lines=200).classes("w-full h-48 bg-slate-950 p-4 font-mono text-xs")

            # --- Surveys Tab ---
            with ui.tab_panel("surveys"):
                build_survey_editor(state, save_state)

            # --- Demographics Tab ---
            with ui.tab_panel("demographics"):
                build_demographics_editor(state, save_state)

            # --- Heart Rate Tab ---
            with ui.tab_panel("heart_rate"):
                build_heart_rate_tab(state, save_state, panels)

            # --- Results Tab ---
            with ui.tab_panel("results"):
                results_container = ui.column().classes("w-full gap-6")
                
                def rebuild_results():
                    results_container.clear()
                    with results_container:
                        if state.has_results():
                            _build_results(state)
                        else:
                            with ui.column().classes("w-full items-center py-20 gap-4 text-slate-500"):
                                ui.icon("grid_off", size="4rem")
                                ui.label("No simulation data available yet.").classes("text-xl")
                                ui.button("Go to Simulate", on_click=lambda: panels.set_value("simulate")).props("outline")

                rebuild_results()

            # --- Analytics Tab ---
            with ui.tab_panel("analytics"):
                from src.web.pages.analytics import build_analytics
                build_analytics(state)

    # --- Dialogs ---
    with ui.dialog() as upload_dialog, ui.card().classes("p-6 bg-slate-800 w-96"):
        ui.label("Upload Save File").classes("text-xl font-bold text-white mb-2")
        ui.label("Loading a new save will overwrite your current session.").classes("text-slate-400 text-sm mb-4")
        ui.upload(on_upload=_handle_upload, auto_upload=True).props('accept=".json" flat color=indigo').classes("w-full")
        ui.button("Close", on_click=upload_dialog.close).props("flat").classes("w-full mt-2")

    async def handle_generate():
        progress_section.style("display:block;")
        generate_btn.disable()
        progress_bar.set_value(0)
        status_label.text = "Initializing..."
        log_output.clear()

        def on_progress(completed, total):
            progress_bar.set_value(completed / total if total > 0 else 0)
            status_label.text = f"{completed}/{total} complete"

        def on_log(msg):
            log_output.push(msg)

        try:
            study_config, surveys, demographics = state.to_parsed_objects()

            results = await run_study_core(
                study=study_config,
                surveys=surveys,
                demographics=demographics,
                count=int(state.settings.get("count", 50)),
                concurrency=int(state.settings.get("concurrency", 10)),
                model=state.settings.get("model", "openai/gpt-4o-mini"),
                temperature=float(state.settings.get("temperature", 1.0)),
                max_retries=int(state.settings.get("max_retries", 3)),
                on_progress=on_progress,
                on_log=on_log,
            )

            state.results = [r.model_dump() for r in results]
            save_state()

            ui.notify("Generation complete!", type="positive", icon="check_circle")
            rebuild_results()
            panels.set_value("results")

        except Exception as e:
            on_log(f"ERROR: {e}")
            ui.notify(f"Error: {e}", type="negative")
        finally:
            generate_btn.enable()


def _build_results(state: SessionState):
    with ui.row().classes("w-full items-center justify-between"):
        with ui.column().classes("gap-1"):
            ui.label("Simulation Results").classes("text-2xl font-bold text-white")
            ui.label(f"Generated {len(state.results)} total persona records").classes("text-slate-400")
        
        with ui.row().classes("gap-2"):
             ui.badge(f"{len(state.get_survey_ids())} Surveys", color="indigo").classes("p-2")
             ui.button("Subjects CSV", on_click=lambda: _download_subjects_csv(state), icon="download") \
                 .props("outline dense").classes("text-indigo-400")

    records = [PersonaRecord(**r) for r in state.results]
    survey_ids = state.get_survey_ids()

    if not survey_ids:
        return

    with ui.tabs().classes("w-full bg-slate-900/30 rounded-xl p-1") as result_tabs:
        for sid in survey_ids:
            ui.tab(sid).classes("rounded-lg capitalize")

    with ui.tab_panels(result_tabs, value=survey_ids[0]).classes("bg-transparent w-full"):
        for sid in survey_ids:
            with ui.tab_panel(sid):
                with ui.column().classes("w-full gap-4"):
                    with ui.row().classes("w-full justify-end gap-2"):
                        ui.button("CSV", on_click=lambda sid=sid: _download_csv(state, sid), icon="download") \
                            .props("outline dense").classes("text-indigo-400")
                        ui.button("JSON", on_click=lambda sid=sid: _download_json(state, sid), icon="download") \
                            .props("outline dense").classes("text-indigo-400")
                    
                    survey_records = _extract_survey_records(records, sid)
                    _build_survey_table(survey_records, sid)


def _build_survey_table(records: list[PersonaRecord], survey_id: str):
    if not records:
        ui.label("No data for this survey.").classes("text-grey")
        return

    columns = [
        {"name": "response_id", "label": "ID", "field": "response_id", "sortable": True, "align": "left"},
        {"name": "group", "label": "Group", "field": "group", "align": "left"},
    ]

    for k in records[0].persona:
        columns.append({"name": k, "label": k.replace("_", " ").title(), "field": k, "align": "left"})

    for sr in records[0].surveys:
        if sr.survey_id == survey_id:
            for k in sr.responses:
                columns.append({"name": k, "label": k, "field": f"{survey_id}__{k}", "align": "left"})

    rows = []
    for r in records:
        row: dict[str, Any] = {"response_id": r.response_id, "group": r.group}
        row.update(r.persona)
        for sr in r.surveys:
            if sr.survey_id == survey_id:
                for k, v in sr.responses.items():
                    col = f"{survey_id}__{k}"
                    if isinstance(v, list):
                        row[col] = "; ".join(str(x) for x in v)
                    else:
                        row[col] = str(v) if v is not None else ""
        rows.append(row)

    ui.table(columns=columns, rows=rows, pagination={"rowsPerPage": 15}) \
        .props('flat bordered dense binary-state-sort dark') \
        .classes("w-full bg-slate-900 border border-slate-700 text-slate-300")


def _download_csv(state: SessionState, survey_id: str):
    records = [PersonaRecord(**r) for r in state.results]
    survey_records = _extract_survey_records(records, survey_id)
    content = generate_csv_content(survey_records)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as f:
        f.write(content.encode("utf-8"))
        ui.download(f.name, filename=f"{survey_id}_responses.csv")


def _download_json(state: SessionState, survey_id: str):
    records = [PersonaRecord(**r) for r in state.results]
    survey_records = _extract_survey_records(records, survey_id)
    content = json.dumps([r.model_dump() for r in survey_records], indent=2, ensure_ascii=False)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as f:
        f.write(content.encode("utf-8"))
        ui.download(f.name, filename=f"{survey_id}_responses.json")


def _download_subjects_csv(state: SessionState):
    records = [PersonaRecord(**r) for r in state.results]
    content = generate_subjects_csv(records)
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as f:
        f.write(content.encode("utf-8"))
        ui.download(f.name, filename="subjects.csv")


async def _handle_upload(e):
    try:
        content = await e.file.read()
        new_state = SessionState.from_json(content.decode("utf-8"))
        if not new_state.study or not new_state.surveys:
            ui.notify("Invalid save file", type="warning")
            return
        app.storage.user["state"] = new_state.to_dict()
        ui.navigate.to("/")
    except Exception as ex:
        ui.notify(f"Error: {ex}", type="negative")


def _handle_download(state: SessionState):
    content = state.to_json().encode("utf-8")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as f:
        f.write(content)
        ui.download(f.name, filename="survey_save.json")


def _handle_reset():
    app.storage.user["state"] = SessionState.get_defaults().to_dict()
    ui.navigate.to("/")


def _logout():
    app.storage.user["authenticated"] = False
    ui.navigate.to("/login")
