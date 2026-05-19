from __future__ import annotations

import json
import logging
from typing import Any, Callable

from nicegui import ui

from src.web.state import SessionState

log = logging.getLogger(__name__)

QUESTION_TYPES = [
    "likert_5",
    "likert_7",
    "multiple_choice",
    "checkbox",
    "rank",
    "open_text",
    "yes_no",
    "integer",
    "nps",
]

DEMOGRAPHIC_MODES = [
    "sample",
    "weighted_sample",
    "weighted_numeric",
    "random_range",
    "random_int",
    "constant",
    "combine",
    "pick_combine",
    "fixed_pool",
]

QUESTION_TYPE_LABELS = {
    "likert_5": "Likert Scale (1-5)",
    "likert_7": "Likert Scale (1-7)",
    "multiple_choice": "Multiple Choice",
    "checkbox": "Checkbox (select many)",
    "rank": "Rank Order",
    "open_text": "Open Text",
    "yes_no": "Yes / No",
    "integer": "Integer",
    "nps": "NPS (0-10)",
}

QUESTION_TYPE_ICONS = {
    "likert_5": "format_list_numbered",
    "likert_7": "format_list_numbered",
    "multiple_choice": "radio_button_checked",
    "checkbox": "check_box",
    "rank": "reorder",
    "open_text": "short_text",
    "yes_no": "thumbs_up_down",
    "integer": "pin",
    "nps": "speed",
}

MODE_LABELS = {
    "sample": "Random from list",
    "weighted_sample": "Weighted random",
    "weighted_numeric": "Weighted numeric",
    "random_range": "Random decimal range",
    "random_int": "Random integer range",
    "constant": "Fixed value",
    "combine": "Combine parts",
    "pick_combine": "Pick and combine",
    "fixed_pool": "Fixed persona pool",
}

GROUP_COLORS = [
    "indigo",
    "emerald",
    "amber",
    "rose",
    "cyan",
    "purple",
    "orange",
    "teal",
]


def _parse_lines(text: str) -> list[str]:
    return [line.strip() for line in text.strip().split("\n") if line.strip()]


def _parse_weighted(text: str) -> dict[str, float]:
    result = {}
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        if ":" in line:
            key, val = line.rsplit(":", 1)
            try:
                result[key.strip()] = float(val.strip())
            except ValueError:
                result[key.strip()] = 0.0
    return result


def _format_weighted(data: dict[str, float]) -> str:
    return "\n".join(f"{k}:{v}" for k, v in data.items())


def _format_parts(parts: list[list[str]]) -> str:
    return "\n".join(",".join(str(x) for x in part) for part in parts)


def _parse_parts(text: str) -> list[list[str]]:
    return [
        [x.strip() for x in line.split(",") if x.strip()]
        for line in text.strip().split("\n")
        if line.strip()
    ]


def _build_distribution_charts(personas: list) -> None:
    from collections import Counter
    import math

    DARK_TEXT = "#cbd5e1"
    DARK_SUBTEXT = "#64748b"
    DARK_GRID = "#334155"
    PALETTE = [
        "#818cf8", "#6366f1", "#4f46e5", "#4338ca", "#a78bfa",
        "#c084fc", "#e879f9", "#f472b6", "#fb7185", "#f97316",
        "#fbbf24", "#a3e635", "#34d399", "#22d3ee", "#38bdf8",
    ]

    if not personas:
        return

    ui.label("Distributions").classes("text-lg font-bold text-white mt-6 mb-2")

    field_names = list(personas[0].attributes.keys())
    values_map: dict[str, list] = {}
    for field in field_names:
        values_map[field] = [p.get(field) for p in personas]

    with ui.row().classes("w-full gap-4 flex-wrap"):
        chart_col_left = ui.column().classes("flex-1 gap-4")
        chart_col_right = ui.column().classes("flex-1 gap-4")

    for idx, field in enumerate(field_names):
        values = values_map[field]
        container = chart_col_left if idx % 2 == 0 else chart_col_right
        label = field.replace("_", " ").title()

        with container:
            with ui.card().classes("w-full p-4 bg-slate-900/40 border border-slate-700/50 rounded-xl"):
                ui.label(label).classes("text-sm font-bold text-slate-300 mb-2")

                numeric_values = []
                is_numeric = True
                for v in values:
                    if isinstance(v, (int, float)):
                        numeric_values.append(v)
                    else:
                        is_numeric = False
                        break

                if is_numeric and numeric_values:
                    _echart_histogram(numeric_values, DARK_TEXT, DARK_SUBTEXT, DARK_GRID)
                else:
                    _echart_category_bar(values, PALETTE, DARK_TEXT, DARK_SUBTEXT, DARK_GRID)


def _echart_toolbox() -> dict:
    return {
        "show": True,
        "right": 10,
        "top": 0,
        "feature": {
            "saveAsImage": {
                "title": "Copy",
                "pixelRatio": 2,
                "backgroundColor": "#0f172a",
            },
        },
        "iconStyle": {"borderColor": "#64748b"},
        "emphasis": {"iconStyle": {"borderColor": "#818cf8"}},
    }


def _echart_histogram(values: list[float], dark_text: str, dark_subtext: str, dark_grid: str):
    import math

    min_val = min(values)
    max_val = max(values)
    mean_val = sum(values) / len(values)
    sorted_vals = sorted(values)
    median_val = sorted_vals[len(sorted_vals) // 2]
    all_int = all(isinstance(v, int) or (isinstance(v, float) and v == int(v)) for v in values)

    if min_val == max_val:
        option = {
            "backgroundColor": "transparent",
            "textStyle": {"color": dark_text},
            "grid": {"left": 35, "right": 15, "top": 10, "bottom": 30},
            "xAxis": {"type": "category", "data": [str(min_val)], "axisLabel": {"color": dark_subtext}},
            "yAxis": {"type": "value", "splitLine": {"lineStyle": {"color": dark_grid}}, "axisLabel": {"color": dark_subtext}},
            "series": [{"type": "bar", "data": [len(values)], "itemStyle": {"color": "#6366f1", "borderRadius": [4, 4, 0, 0]}}],
            "toolbox": _echart_toolbox(),
        }
        ui.echart(option).classes("w-full h-36")
    else:
        if all_int and (max_val - min_val) <= 40:
            unique_vals = sorted(set(int(v) for v in values))
            from collections import Counter
            val_counts = Counter(int(v) for v in values)
            bins = [str(v) for v in unique_vals]
            counts = [val_counts[v] for v in unique_vals]
        else:
            bin_count = min(max(8, math.ceil(2 * math.sqrt(len(values)))), 25)
            bin_width = (max_val - min_val) / bin_count
            bins = []
            counts = []
            fmt = ".0f" if all_int else ".1f"
            for i in range(bin_count):
                lo = min_val + i * bin_width
                hi = lo + bin_width
                bins.append(f"{lo:{fmt}}")
                counts.append(sum(1 for v in values if lo <= v < (hi if i < bin_count - 1 else hi + 0.001)))

        option = {
            "backgroundColor": "transparent",
            "textStyle": {"color": dark_text},
            "grid": {"left": 35, "right": 15, "top": 10, "bottom": 30},
            "xAxis": {
                "type": "category",
                "data": bins,
                "name": "Value",
                "nameTextStyle": {"color": dark_subtext},
                "axisLine": {"lineStyle": {"color": dark_grid}},
                "axisLabel": {"color": dark_subtext, "rotate": 30, "fontSize": 10},
            },
            "yAxis": {
                "type": "value",
                "name": "Count",
                "nameTextStyle": {"color": dark_subtext},
                "splitLine": {"lineStyle": {"color": dark_grid}},
                "axisLabel": {"color": dark_subtext},
            },
            "series": [{
                "type": "bar",
                "data": counts,
                "itemStyle": {"color": "#6366f1", "borderRadius": [2, 2, 0, 0]},
                "barMaxWidth": 48,
            }],
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
            "toolbox": _echart_toolbox(),
        }
        ui.echart(option).classes("w-full h-48")

    with ui.row().classes("gap-4 text-xs"):
        ui.label(f"N={len(values)}").style(f"color:{dark_subtext}")
        ui.label(f"Mean: {mean_val:.1f}").style(f"color:{dark_subtext}")
        ui.label(f"Median: {median_val:.1f}").style(f"color:{dark_subtext}")
        ui.label(f"Min: {min_val}").style(f"color:{dark_subtext}")
        ui.label(f"Max: {max_val}").style(f"color:{dark_subtext}")


def _echart_category_bar(values: list, palette: list, dark_text: str, dark_subtext: str, dark_grid: str):
    from collections import Counter

    counter = Counter(str(v) for v in values)
    items = counter.most_common()

    if len(items) <= 8:
        labels = [item[0] for item in items]
        counts = [item[1] for item in items]
        colors = palette[:len(labels)]

        pie_data = [{"value": c, "name": l} for l, c in items]
        option = {
            "backgroundColor": "transparent",
            "textStyle": {"color": dark_text},
            "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
            "legend": {
                "orient": "horizontal",
                "bottom": 0,
                "textStyle": {"color": dark_subtext, "fontSize": 10},
            },
            "series": [{
                "type": "pie",
                "radius": ["35%", "65%"],
                "center": ["50%", "45%"],
                "avoidLabelOverlap": True,
                "itemStyle": {"borderRadius": 4, "borderColor": "#1e293b", "borderWidth": 2},
                "label": {"show": False},
                "emphasis": {"label": {"show": True, "fontSize": 12, "fontWeight": "bold"}},
                "data": pie_data,
                "color": colors,
            }],
            "toolbox": _echart_toolbox(),
        }
        ui.echart(option).classes("w-full h-40")
    else:
        labels = [item[0][:15] for item in items]
        counts = [item[1] for item in items]

        option = {
            "backgroundColor": "transparent",
            "textStyle": {"color": dark_text},
            "grid": {"left": 100, "right": 30, "top": 10, "bottom": 10},
            "xAxis": {
                "type": "value",
                "name": "Count",
                "nameTextStyle": {"color": dark_subtext},
                "splitLine": {"lineStyle": {"color": dark_grid}},
                "axisLabel": {"color": dark_subtext},
            },
            "yAxis": {
                "type": "category",
                "data": labels,
                "name": "Category",
                "nameTextStyle": {"color": dark_subtext},
                "axisLine": {"lineStyle": {"color": dark_grid}},
                "axisLabel": {"color": dark_subtext, "width": 90, "overflow": "truncate", "fontSize": 10},
            },
            "series": [{
                "type": "bar",
                "data": counts,
                "itemStyle": {"color": "#6366f1", "borderRadius": [0, 4, 4, 0]},
                "barMaxWidth": 20,
            }],
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
            "toolbox": _echart_toolbox(),
        }
        ui.echart(option).classes("w-full h-40")

    with ui.row().classes("gap-4 text-xs"):
        ui.label(f"N={len(values)}").style(f"color:{dark_subtext}")
        ui.label(f"Unique: {len(items)}").style(f"color:{dark_subtext}")


# ─── Demographics Editor ───


def _generate_preview(state: SessionState, preview_container, active_config_holder: list[str] | None = None) -> None:
    import tempfile
    from src.models.persona import DemographicsConfig
    from src.persona_generator import generate_batch
    from src.pipeline import generate_subjects_csv

    if active_config_holder:
        config_name = active_config_holder[0]
    else:
        config_name = list(state.demographics.keys())[0] if state.demographics else None
    if not config_name:
        ui.notify("No demographics profile to preview", type="warning")
        return

    raw_config = state.demographics[config_name]
    if not raw_config:
        ui.notify("Demographics profile is empty", type="warning")
        return

    count = int(state.settings.get("count", 50))

    try:
        config = DemographicsConfig.from_raw(raw_config)
    except Exception as e:
        ui.notify(f"Invalid demographics config: {e}", type="negative")
        return

    try:
        personas = generate_batch(config, count)
    except Exception as e:
        ui.notify(f"Generation error: {e}", type="negative")
        return

    preview_container.clear()
    with preview_container:
        with ui.card().classes("w-full p-6 bg-slate-800/50 border border-slate-700 shadow-md rounded-2xl"):
            with ui.row().classes("w-full items-center justify-between mb-4"):
                with ui.column().classes("gap-1"):
                    ui.label("Preview").classes("text-xl font-bold text-white")
                    ui.label(f"{count} personas generated from \"{config_name}\"").classes("text-slate-400 text-sm")

                def _download():
                    from src.models.response import PersonaRecord
                    from nicegui import ui as _ui
                    records = [
                        PersonaRecord(response_id=i + 1, group="preview", persona=p.attributes, surveys=[])
                        for i, p in enumerate(personas)
                    ]
                    content = generate_subjects_csv(records)
                    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as f:
                        f.write(content.encode("utf-8"))
                    _ui.download(f.name, filename=f"{config_name}_preview.csv")

                ui.button("Download CSV", icon="download", on_click=_download) \
                    .props('outline dense color=indigo-6').classes('rounded-xl')

            columns = [
                {"name": "row", "label": "#", "field": "row", "align": "left", "sortable": True},
            ]
            for k in personas[0].attributes:
                columns.append({
                    "name": k, "label": k.replace("_", " ").title(),
                    "field": k, "align": "left", "sortable": True,
                })

            rows = []
            for i, p in enumerate(personas):
                row = {"row": i + 1}
                row.update(p.attributes)
                rows.append(row)

            ui.table(columns=columns, rows=rows, pagination={"rowsPerPage": 15}) \
                .props('flat bordered dense binary-state-sort dark') \
                .classes("w-full bg-slate-900 border border-slate-700 text-slate-300")

            _build_distribution_charts(personas)

            ui.button("Close Preview", icon="close", on_click=preview_container.clear) \
                .props('flat dense color=slate-4').classes('mt-2')


def build_demographics_editor(state: SessionState, save_state: Callable) -> None:
    with ui.row().classes("w-full items-center justify-between mb-4"):
        with ui.column().classes("gap-1"):
            ui.label("Demographics Profiles").classes("text-2xl font-bold text-white")
            ui.label("Define named demographics profiles. Each group can use a different profile.").classes("text-slate-400")
        with ui.row().classes("gap-2"):
            ui.button("Generate Preview", icon="science", on_click=lambda: _generate_preview(state, preview_container, active_config_holder)) \
                .props('outline color=indigo-6').classes('rounded-xl px-6')
            ui.button("Add Profile", icon="add", on_click=lambda: _add_demographics_config_dialog(state, save_state, rebuild_outer)) \
                .props('unelevated color=indigo-6').classes('rounded-xl px-6')

    preview_container = ui.column().classes("w-full gap-4")

    config_names = list(state.demographics.keys())
    if not config_names:
        config_names = ["Default"]
        state.demographics["Default"] = {}
        save_state()

    active_config_holder = [config_names[0]]

    config_tabs_container = ui.column().classes("w-full gap-2")
    fields_container = ui.column().classes("w-full gap-4")

    def rebuild_outer():
        config_names_now = list(state.demographics.keys())
        if not config_names_now:
            state.demographics["Default"] = {}
            save_state()
            config_names_now = ["Default"]
        active_config_holder[0] = config_names_now[0]
        rebuild_tabs()
        rebuild_fields()

    def rebuild_tabs():
        config_tabs_container.clear()
        with config_tabs_container:
            names = list(state.demographics.keys())
            with ui.row().classes("w-full gap-2 flex-wrap"):
                for name in names:
                    is_active = name == active_config_holder[0]
                    btn_classes = "rounded-xl px-4 py-2 text-sm font-bold transition-all "
                    if is_active:
                        btn_classes += "bg-indigo-600 text-white"
                    else:
                        btn_classes += "bg-slate-800 text-slate-400 hover:text-white hover:bg-slate-700 border border-slate-700"

                    with ui.button(name, on_click=lambda n=name: _switch_config(n)).classes(btn_classes):
                        pass
                    if is_active:
                        ui.button(icon="content_copy", on_click=lambda n=name: _clone_config(n, state, save_state, rebuild_outer)) \
                            .props("flat dense size=xs").classes("text-slate-400")
                        ui.button(icon="edit", on_click=lambda n=name: _rename_config_dialog(n, state, save_state, rebuild_outer)) \
                            .props("flat dense size=xs").classes("text-slate-400")
                        ui.button(icon="delete", on_click=lambda n=name: _remove_config(n, state, save_state, rebuild_outer)) \
                            .props("flat dense size=xs color=rose-4")

    def rebuild_fields():
        fields_container.clear()
        config_name = active_config_holder[0]
        config_data = state.demographics.get(config_name, {})
        with fields_container:
            if not config_data:
                with ui.column().classes("w-full items-center py-20 bg-slate-800/20 rounded-2xl border-2 border-dashed border-slate-700"):
                    ui.icon("people", size="4rem").classes("text-slate-600")
                    ui.label("No fields defined in this profile").classes("text-slate-500 mt-2")

            with ui.row().classes("w-full justify-end"):
                ui.button("Add Field", icon="add", on_click=lambda: _add_field_dialog(state, save_state, config_name, rebuild_fields)) \
                    .props('unelevated color=indigo-6 dense').classes('rounded-xl px-4')

            for field_name in list(config_data.keys()):
                _build_field_card(state, save_state, config_name, field_name, rebuild_fields)

    def _switch_config(name):
        active_config_holder[0] = name
        rebuild_tabs()
        rebuild_fields()

    rebuild_tabs()
    rebuild_fields()


def _add_demographics_config_dialog(state, save_state, rebuild):
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Add Demographics Profile").classes("text-xl font-bold text-white mb-4")
        name_input = ui.input("Profile Name").props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Create", on_click=lambda: _create_config(name_input.value, state, save_state, dialog, rebuild)) \
                .props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _create_config(name, state, save_state, dialog, rebuild):
    if not name or not name.strip():
        return
    name = name.strip()
    if name in state.demographics:
        ui.notify("Profile already exists", type="warning")
        return
    state.demographics[name] = {}
    save_state()
    dialog.close()
    rebuild()


def _rename_config_dialog(old_name, state, save_state, rebuild):
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Rename Profile").classes("text-xl font-bold text-white mb-4")
        name_input = ui.input("New Name", value=old_name).props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Rename", on_click=lambda: _do_rename_config(
                old_name, name_input.value, state, save_state, dialog, rebuild
            )).props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _do_rename_config(old_name, new_name, state, save_state, dialog, rebuild):
    if not new_name or not new_name.strip() or new_name.strip() == old_name:
        dialog.close()
        return
    new_name = new_name.strip()
    if new_name in state.demographics:
        ui.notify("Profile already exists", type="warning")
        return
    data = state.demographics.pop(old_name)
    state.demographics[new_name] = data
    for group_name, group_cfg in state.study.get("sequences", {}).items():
        if isinstance(group_cfg, dict) and group_cfg.get("demographics") == old_name:
            group_cfg["demographics"] = new_name
    save_state()
    dialog.close()
    rebuild()


def _remove_config(name, state, save_state, rebuild):
    if len(state.demographics) <= 1:
        ui.notify("Must have at least one profile", type="warning")
        return
    del state.demographics[name]
    save_state()
    rebuild()


def _clone_config(name, state, save_state, rebuild):
    import copy
    base_data = state.demographics.get(name)
    if base_data is None:
        return
    new_name = f"{name} (copy)"
    suffix = 2
    while new_name in state.demographics:
        new_name = f"{name} (copy {suffix})"
        suffix += 1
    state.demographics[new_name] = copy.deepcopy(base_data)
    save_state()
    ui.notify(f"Cloned as '{new_name}'", type="positive")
    rebuild()


def _build_field_card(state: SessionState, save_state: Callable, config_name: str, field_name: str, rebuild: Callable):
    config_data = state.demographics.get(config_name, {})
    field_config = config_data.get(field_name, {})
    mode = field_config.get("mode", "sample")

    with ui.card().classes("w-full p-6 bg-slate-800/50 border border-slate-700 shadow-md rounded-2xl"):
        with ui.row().classes("w-full items-center gap-4 mb-4"):
            ui.icon("fingerprint").classes("text-indigo-400 text-2xl")
            ui.label(field_name).classes("text-xl font-bold text-white flex-1")

            ui.select(
                {m: MODE_LABELS.get(m, m) for m in DEMOGRAPHIC_MODES},
                value=mode,
                on_change=lambda e: _change_mode(e.value, state, save_state, config_name, field_name, mode_settings_container),
            ).props('outlined dense rounded').classes("w-64 bg-slate-900 rounded-full")

            ui.button(icon="delete", on_click=lambda: _remove_field(state, save_state, config_name, field_name, rebuild)) \
                .props("flat dense color=rose-4").classes("hover:bg-rose-900/20 rounded-lg p-2")

        mode_settings_container = ui.column().classes("w-full pl-10")
        _build_mode_ui(mode_settings_container, state, save_state, config_name, field_name, mode, field_config)

        ui.html("<hr class='border-slate-700/50 my-4'>")
        ui.label("LLM Behavior Hint").classes("text-xs font-bold text-slate-500 uppercase pl-10 mb-1")
        ui.label("Explain to the LLM how this demographic should influence responses. Left blank to ignore.").classes("text-slate-600 text-xs pl-10 mb-2")
        ui.textarea(
            placeholder="E.g. 'Consider how age affects technology comfort and health priorities.'",
            value=field_config.get("description", ""),
            on_change=lambda e: _save_description(state, save_state, config_name, field_name, e.value),
        ).props('outlined autogrow').classes("w-full bg-slate-950/50 rounded-xl text-sm")


def _change_mode(new_mode, state, save_state, config_name, field_name, container):
    config_data = state.demographics.setdefault(config_name, {})
    config_data[field_name] = _default_config_for_mode(new_mode, config_data.get(field_name, {}))
    save_state()
    _build_mode_ui(container, state, save_state, config_name, field_name, new_mode, config_data[field_name])


def _default_config_for_mode(mode: str, current: dict) -> dict:
    base = {"mode": mode}
    if desc := current.get("description"):
        base["description"] = desc
    match mode:
        case "sample":
            base["values"] = current.get("values", ["Option 1"])
        case "weighted_sample":
            base["values"] = current.get("values", {"Option 1": 1.0})
        case "weighted_numeric":
            base["values"] = current.get("values", {"18-25": 0.5, "26-35": 0.3, "36-65": 0.2})
            base["is_int"] = current.get("is_int", True)
        case "random_range":
            base["min"] = current.get("min", 1.0)
            base["max"] = current.get("max", 5.0)
            base["decimal_places"] = current.get("decimal_places", 1)
            if dist := current.get("distribution"):
                base["distribution"] = dist
                base["mean"] = current.get("mean")
                base["std"] = current.get("std")
                base["skew"] = current.get("skew")
        case "random_int":
            base["min"] = current.get("min", 18)
            base["max"] = current.get("max", 75)
            if dist := current.get("distribution"):
                base["distribution"] = dist
                base["mean"] = current.get("mean")
                base["std"] = current.get("std")
                base["skew"] = current.get("skew")
        case "constant":
            base["value"] = current.get("value", "")
        case "combine":
            base["parts"] = current.get("parts", [["part1a", "part1b"]])
            base["separator"] = current.get("separator", "")
        case "pick_combine":
            base["lists"] = current.get("lists", [["item1a", "item1b"]])
        case "fixed_pool":
            base["personas"] = current.get("personas", [{}])
    return base


def _build_mode_ui(container, state, save_state, config_name, field_name, mode, field_config):
    container.clear()
    with container:
        match mode:
            case "sample":
                text = "\n".join(str(v) for v in field_config.get("values", []))
                ui.textarea(
                    "Values (one per line)",
                    value=text,
                    on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"values": _parse_lines(e.value)}),
                ).props('outlined autogrow').classes("w-full bg-slate-900/50 rounded-xl")

            case "weighted_sample":
                text = _format_weighted(field_config.get("values", {}))
                ui.textarea(
                    "Values (format: name:weight, one per line)",
                    value=text,
                    on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"values": _parse_weighted(e.value)}),
                ).props('outlined autogrow').classes("w-full bg-slate-900/50 rounded-xl")

            case "weighted_numeric":
                text = _format_weighted(field_config.get("values", {}))
                ui.textarea(
                    "Values (format: value_or_range:weight, one per line)",
                    value=text,
                    on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"values": _parse_weighted(e.value)}),
                ).props('outlined autogrow').classes("w-full bg-slate-900/50 rounded-xl")
                ui.label("Use single values (e.g. 25:0.3) or ranges (e.g. 18-25:0.5). Ranges pick a random number within the range.").classes("text-xs text-slate-500 mt-1")
                ui.switch(
                    "Integer output",
                    value=field_config.get("is_int", True),
                    on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"is_int": e.value}),
                ).classes("mt-2")

            case "random_range":
                with ui.row().classes("gap-6 items-center"):
                    ui.number("Min", value=field_config.get("min", 0), step=0.1,
                               on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"min": e.value})) \
                        .props('outlined dense').classes("w-32")
                    ui.number("Max", value=field_config.get("max", 1), step=0.1,
                               on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"max": e.value})) \
                        .props('outlined dense').classes("w-32")
                    ui.number("Decimals", value=field_config.get("decimal_places", 1), step=1,
                               on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"decimal_places": int(e.value)})) \
                        .props('outlined dense').classes("w-32")

                _build_distribution_ui(
                    container, state, save_state, config_name, field_name,
                    field_config, is_int=False,
                )

            case "random_int":
                with ui.row().classes("gap-6 items-center"):
                    ui.number("Min", value=field_config.get("min", 0), step=1,
                               on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"min": int(e.value)})) \
                        .props('outlined dense').classes("w-32")
                    ui.number("Max", value=field_config.get("max", 100), step=1,
                               on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"max": int(e.value)})) \
                        .props('outlined dense').classes("w-32")

                _build_distribution_ui(
                    container, state, save_state, config_name, field_name,
                    field_config, is_int=True,
                )

            case "constant":
                ui.input("Fixed Value", value=str(field_config.get("value", "")),
                         on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"value": e.value})) \
                    .props('outlined dense').classes("w-full max-w-md bg-slate-900/50 rounded-xl")

            case "combine":
                text = _format_parts(field_config.get("parts", []))
                ui.textarea(
                    "Parts (one group per line, items comma-separated)",
                    value=text,
                    on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"parts": _parse_parts(e.value)}),
                ).props('outlined autogrow').classes("w-full bg-slate-900/50 rounded-xl")
                ui.input("Separator", value=field_config.get("separator", ""),
                         on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"separator": e.value})) \
                    .props('outlined dense').classes("w-32 mt-2")

            case "pick_combine":
                text = _format_parts(field_config.get("lists", []))
                ui.textarea(
                    "Lists (one per line, items comma-separated)",
                    value=text,
                    on_change=lambda e: _save_mode_data(state, save_state, config_name, field_name, {"lists": _parse_parts(e.value)}),
                ).props('outlined autogrow').classes("w-full bg-slate-900/50 rounded-xl")

            case "fixed_pool":
                text = json.dumps(field_config.get("personas", []), indent=2)
                ui.textarea(
                    "Personas (JSON array of objects)",
                    value=text,
                    on_change=lambda e: _save_fixed_pool(e.value, state, save_state, config_name, field_name),
                ).props('outlined autogrow').classes("w-full bg-slate-950 font-mono text-xs rounded-xl p-4")


def _build_distribution_ui(
    parent_container, state, save_state, config_name, field_name,
    field_config: dict, is_int: bool,
):
    current_dist = field_config.get("distribution", "uniform")
    current_mean = field_config.get("mean")
    current_std = field_config.get("std")
    current_skew = field_config.get("skew")

    if current_mean is None:
        current_mean = (field_config.get("min", 0) + field_config.get("max", 1)) / 2
    if current_std is None:
        current_std = (field_config.get("max", 1) - field_config.get("min", 0)) / 4

    with parent_container:
        ui.select(
            {
                "uniform": "Uniform",
                "normal": "Normal (bell curve)",
                "skewed": "Skewed (beta distribution)",
            },
            value=current_dist,
            label="Distribution",
            on_change=lambda e: _on_distribution_change(
                e.value, state, save_state, config_name, field_name, parent_container,
                field_config, is_int,
            ),
        ).props('outlined dense').classes("w-64")

        if current_dist == "normal":
            with ui.row().classes("gap-6 items-center mt-2") as params_row:
                ui.number("Mean", value=current_mean, step=1 if is_int else 0.1,
                           on_change=lambda e: _save_mode_data(
                               state, save_state, config_name, field_name,
                               {"mean": int(e.value) if is_int else e.value},
                           )) \
                    .props('outlined dense').classes("w-32")
                ui.number("Std Dev", value=current_std, step=0.1,
                           on_change=lambda e: _save_mode_data(
                               state, save_state, config_name, field_name,
                               {"std": e.value},
                           )) \
                    .props('outlined dense').classes("w-32")

        elif current_dist == "skewed":
            skew_val = current_skew if current_skew is not None else 0.0
            with ui.row().classes("w-full items-center gap-6 mt-2"):
                ui.slider(
                    min=-0.95, max=0.95, step=0.05, value=skew_val,
                    on_change=lambda e: _save_mode_data(
                        state, save_state, config_name, field_name,
                        {"skew": e.value},
                    ),
                ).props("label-always").classes("flex-1")
            with ui.row().classes("gap-2 items-center mt-1"):
                ui.icon("trending_down", size="xs").classes("text-amber-400")
                ui.label("Left skew (clusters near max)").classes("text-xs text-slate-500")
                ui.label("|").classes("text-xs text-slate-600")
                ui.icon("trending_up", size="xs").classes("text-indigo-400")
                ui.label("Right skew (clusters near min)").classes("text-xs text-slate-500")
            ui.label("Tip: e.g. age 18-65 with skew +0.5 gives mean ~25").classes("text-xs text-slate-600 mt-1")


def _on_distribution_change(
    new_dist, state, save_state, config_name, field_name,
    parent_container, field_config, is_int,
):
    updates: dict[str, Any] = {"distribution": new_dist}
    if new_dist == "normal":
        lo = field_config.get("min", 0)
        hi = field_config.get("max", 1)
        updates["mean"] = int((lo + hi) / 2) if is_int else (lo + hi) / 2
        updates["std"] = (hi - lo) / 4
        updates["skew"] = None
    elif new_dist == "skewed":
        updates["mean"] = None
        updates["std"] = None
        updates["skew"] = 0.5
    else:
        updates["mean"] = None
        updates["std"] = None
        updates["skew"] = None
    _save_mode_data(state, save_state, config_name, field_name, updates)
    mode = field_config.get("mode", "random_int" if is_int else "random_range")
    _build_mode_ui(
        parent_container, state, save_state, config_name, field_name,
        mode, state.demographics[config_name][field_name],
    )


def _save_mode_data(state, save_state, config_name, field_name, updates: dict):
    config_data = state.demographics.setdefault(config_name, {})
    config_data.setdefault(field_name, {}).update(updates)
    save_state()


def _save_description(state, save_state, config_name, field_name, value):
    config_data = state.demographics.setdefault(config_name, {})
    config_data.setdefault(field_name, {})["description"] = value
    save_state()


def _save_fixed_pool(text, state, save_state, config_name, field_name):
    try:
        personas = json.loads(text)
        config_data = state.demographics.setdefault(config_name, {})
        config_data.setdefault(field_name, {})["personas"] = personas
        save_state()
    except json.JSONDecodeError:
        pass


def _remove_field(state, save_state, config_name, field_name, rebuild):
    config_data = state.demographics.get(config_name, {})
    if field_name in config_data:
        del config_data[field_name]
    save_state()
    rebuild()


def _add_field_dialog(state, save_state, config_name, rebuild):
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Add Demographic Field").classes("text-xl font-bold text-white mb-2")
        ui.label("E.g. age, gender, occupation, location").classes("text-slate-400 text-sm mb-4")
        name_input = ui.input("Field Name").props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Create Field", on_click=lambda: _create_field(name_input.value, state, save_state, config_name, dialog, rebuild)) \
                .props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _create_field(name, state, save_state, config_name, dialog, rebuild):
    if not name or not name.strip():
        return
    name = name.strip()
    config_data = state.demographics.setdefault(config_name, {})
    if name in config_data:
        ui.notify("Field already exists", type="warning")
        return
    config_data[name] = {"mode": "sample", "values": ["Option 1"]}
    save_state()
    dialog.close()
    rebuild()


# ─── Survey Editor ───


def build_survey_editor(state: SessionState, save_state: Callable) -> None:
    with ui.row().classes("w-full items-center justify-between mb-4"):
        with ui.column().classes("gap-1"):
            ui.label("Study & Surveys").classes("text-2xl font-bold text-white")
            ui.label("Configure your study flow and survey questions").classes("text-slate-400")

    with ui.column().classes("w-full gap-8"):
        _build_study_settings(state, save_state)

        ui.label("Surveys List").classes("text-xl font-bold text-white mt-4")
        surveys_container = ui.column().classes("w-full gap-4")

        def rebuild_surveys():
            surveys_container.clear()
            with surveys_container:
                for sid in list(state.surveys.keys()):
                    _build_survey_card(state, save_state, sid, rebuild_surveys)

                ui.button("Add New Survey", icon="add", on_click=lambda: _add_survey_dialog(state, save_state, rebuild_surveys)) \
                    .props('unelevated color=indigo-6').classes('w-full h-14 rounded-2xl border-2 border-dashed border-indigo-500/30 bg-indigo-500/5')

        rebuild_surveys()


def _build_study_settings(state, save_state):
    with ui.card().classes("w-full p-6 bg-slate-800/50 border border-slate-700 shadow-lg rounded-2xl"):
        with ui.row().classes("w-full items-center gap-3 mb-6"):
            ui.icon("account_tree", size="2rem").classes("text-indigo-400")
            ui.label("Study Configuration").classes("text-xl font-bold text-white")

        with ui.column().classes("w-full gap-4"):
            ui.input("Study Title", value=state.study.get("title", ""),
                     on_change=lambda e: _set(state.study, "title", e.value, save_state)) \
                .props('outlined rounded').classes("w-full bg-slate-900 rounded-full")

            ui.textarea("Global Context / Description", value=state.study.get("description", ""),
                         on_change=lambda e: _set(state.study, "description", e.value, save_state)) \
                .props('outlined autogrow').classes("w-full bg-slate-900/50 rounded-xl")

        ui.html("<hr class='border-slate-700 my-6'>")

        with ui.row().classes("w-full items-center justify-between mb-4"):
            ui.label("Group Sequences").classes("text-lg font-bold text-white")
            ui.button("Add Group", icon="add", on_click=lambda: _add_group_dialog(state, save_state, rebuild_sequencer)) \
                .props('unelevated color=indigo-6 dense').classes('rounded-xl px-4')

        ui.label("Each group has its own survey sequence. Click + to add surveys, use arrows to reorder.").classes("text-slate-400 text-sm mb-4")

        sequencer_container = ui.column().classes("w-full gap-4")

        def rebuild_sequencer():
            sequencer_container.clear()
            _migrate_sequences(state)
            with sequencer_container:
                _build_sequencer(state, save_state, rebuild_sequencer)

        rebuild_sequencer()


def _migrate_sequences(state):
    seq = state.study.get("sequences", {})
    if not seq:
        return
    needs_migration = any(isinstance(v, list) for v in seq.values())
    if needs_migration:
        new_seq = {}
        for key, val in seq.items():
            if isinstance(val, list):
                new_name = key.replace("group_a", "Group A").replace("group_b", "Group B")
                new_seq[new_name] = {"surveys": val, "demographics": None}
            else:
                new_seq[key] = val
        state.study["sequences"] = new_seq


def _build_sequencer(state, save_state, rebuild_sequencer):
    _migrate_sequences(state)
    sequences = state.study.get("sequences", {})
    demo_names = list(state.demographics.keys())
    all_surveys = {sid: sdata.get("title", sid) for sid, sdata in state.surveys.items()}

    with ui.row().classes("w-full gap-6 items-start flex-wrap"):
        for i, (group_name, group_cfg) in enumerate(sequences.items()):
            color = GROUP_COLORS[i % len(GROUP_COLORS)]
            group_seq = group_cfg.get("surveys", []) if isinstance(group_cfg, dict) else group_cfg
            current_demo = group_cfg.get("demographics", None) if isinstance(group_cfg, dict) else None

            with ui.column().classes(f"w-72 shrink-0 group-track"):
                with ui.column().classes(
                    f"w-full p-3 rounded-xl border"
                ).style(f"background: color-mix(in srgb, var(--color-{color}-950, #0c1a3a) 30%, transparent); border-color: color-mix(in srgb, var(--color-{color}-600, #6366f1) 40%, transparent);"):
                    with ui.row().classes("w-full items-center gap-2 mb-2"):
                        ui.icon("group").classes(f"text-{color}-400")
                        ui.label(group_name).classes(f"text-sm font-bold text-{color}-300 flex-1 group-name")

                        ui.button(icon="edit", on_click=lambda gn=group_name: _rename_group_dialog(
                            state, save_state, gn, rebuild_sequencer
                        )).props("flat dense size=xs").classes(f"text-{color}-400")

                        ui.button(icon="delete", on_click=lambda gn=group_name: _remove_group(
                            state, save_state, gn, rebuild_sequencer
                        )).props("flat dense size=xs color=rose-4")

                    demo_options = {n: n for n in demo_names}
                    demo_options["__none__"] = "(Use default)"
                    current_val = current_demo if current_demo and current_demo in demo_names else "__none__"

                    ui.select(
                        demo_options,
                        value=current_val,
                        label="Demographics",
                        on_change=lambda e, gn=group_name: _set_group_demo(gn, e.value, state, save_state),
                    ).props('outlined dense rounded').classes(f"w-full mb-3 bg-slate-900 rounded-full text-xs")

                    available = {sid: title for sid, title in all_surveys.items() if sid not in group_seq}

                    ui.button(icon="add", on_click=lambda gn=group_name, avail=available: _add_survey_to_group_dialog(gn, avail, state, save_state, rebuild_sequencer)) \
                        .props("flat dense round color=indigo-6 size=sm").classes("w-full mb-2")

                    with ui.column().classes("w-full gap-2"):
                        for idx, sid in enumerate(group_seq):
                            title = state.surveys[sid].get("title", sid) if sid in state.surveys else sid
                            with ui.row().classes("w-full items-center gap-2 p-2 bg-slate-900/50 rounded-lg border border-slate-700/50"):
                                ui.icon("quiz", size="xs").classes("text-indigo-400")
                                ui.label(title).classes("text-white text-xs flex-1 truncate")
                                
                                with ui.row().classes("gap-0"):
                                    up_btn = ui.button(icon="expand_less", on_click=lambda gn=group_name, s=sid, d=-1: _move_survey(gn, s, d, state, save_state, rebuild_sequencer)) \
                                        .props("flat dense size=sm").classes("text-slate-400 hover:text-white")
                                    if idx == 0: up_btn.disable()
                                    
                                    down_btn = ui.button(icon="expand_more", on_click=lambda gn=group_name, s=sid, d=1: _move_survey(gn, s, d, state, save_state, rebuild_sequencer)) \
                                        .props("flat dense size=sm").classes("text-slate-400 hover:text-white")
                                    if idx == len(group_seq) - 1: down_btn.disable()
                                    
                                    ui.button(icon="close", on_click=lambda gn=group_name, s=sid: _remove_survey_from_group(gn, s, state, save_state, rebuild_sequencer)) \
                                        .props("flat dense size=sm color=rose-4")


def _move_survey(group_name, survey_id, direction, state, save_state, rebuild):
    sequences = state.study.get("sequences", {})
    if group_name not in sequences: return
    
    cfg = sequences[group_name]
    if isinstance(cfg, list):
        surveys = cfg
    else:
        surveys = cfg.get("surveys", [])
        
    if survey_id not in surveys: return
    
    idx = surveys.index(survey_id)
    new_idx = idx + direction
    
    if 0 <= new_idx < len(surveys):
        surveys[idx], surveys[new_idx] = surveys[new_idx], surveys[idx]
        save_state()
        rebuild()


def _remove_survey_from_group(group_name, survey_id, state, save_state, rebuild):
    sequences = state.study.get("sequences", {})
    if group_name not in sequences: return
    
    cfg = sequences[group_name]
    if isinstance(cfg, list):
        surveys = cfg
    else:
        surveys = cfg.get("surveys", [])
        
    if survey_id in surveys:
        surveys.remove(survey_id)
        save_state()
        rebuild()


def _add_survey_to_group_dialog(group_name, available, state, save_state, rebuild):
    if not available:
        ui.notify("All surveys already in this group", type="info")
        return
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Add Survey to Group").classes("text-xl font-bold text-white mb-2")
        ui.label(f"Select a survey to add to '{group_name}'").classes("text-slate-400 text-sm mb-4")
        survey_select = ui.select(
            available,
            label="Survey",
        ).props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Add", on_click=lambda: _do_add_survey_to_group(
                group_name, survey_select, state, save_state, dialog, rebuild
            )).props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _do_add_survey_to_group(group_name, survey_select, state, save_state, dialog, rebuild):
    sid = survey_select.value
    if not sid:
        ui.notify("No survey selected", type="warning")
        return
    cfg = state.study.setdefault("sequences", {}).setdefault(group_name, {})
    surveys_list = cfg.setdefault("surveys", [])
    if sid in surveys_list:
        ui.notify("Survey already in this group", type="info")
        return
    surveys_list.append(sid)
    save_state()
    dialog.close()
    rebuild()


def _set_group_demo(group_name, demo_val, state, save_state):
    sequences = state.study.get("sequences", {})
    if group_name in sequences:
        cfg = sequences[group_name]
        if isinstance(cfg, dict):
            cfg["demographics"] = demo_val if demo_val != "__none__" else None
        save_state()


def _add_group_dialog(state, save_state, rebuild_sequencer):
    log.info("_add_group_dialog called")
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Add New Group").classes("text-xl font-bold text-white mb-2")
        ui.label("Give this participant group a descriptive name").classes("text-slate-400 text-sm mb-4")
        name_input = ui.input("Group Name").props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Create Group", on_click=lambda: _create_group(
                name_input.value, state, save_state, dialog, rebuild_sequencer
            )).props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _create_group(name, state, save_state, dialog, rebuild):
    log.info("_create_group called with name='%s'", name)
    if not name or not name.strip():
        log.warning("_create_group: empty name")
        return
    name = name.strip()
    sequences = state.study.setdefault("sequences", {})
    if name in sequences:
        ui.notify("Group already exists", type="warning")
        return
    sequences[name] = {"surveys": [], "demographics": None}
    save_state()
    dialog.close()
    rebuild()


def _remove_group(state, save_state, group_name, rebuild):
    sequences = state.study.get("sequences", {})
    if len(sequences) <= 1:
        ui.notify("Must have at least one group", type="warning")
        return
    del sequences[group_name]
    save_state()
    rebuild()


def _rename_group_dialog(state, save_state, old_name, rebuild):
    log.info("_rename_group_dialog called for %s", old_name)
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Rename Group").classes("text-xl font-bold text-white mb-4")
        name_input = ui.input("New Name", value=old_name).props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Rename", on_click=lambda: _do_rename_group(
                old_name, name_input.value, state, save_state, dialog, rebuild
            )).props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _do_rename_group(old_name, new_name, state, save_state, dialog, rebuild):
    log.info("_do_rename_group: '%s' -> '%s'", old_name, new_name)
    if not new_name or not new_name.strip() or new_name.strip() == old_name:
        dialog.close()
        return
    new_name = new_name.strip()
    sequences = state.study.get("sequences", {})
    if new_name in sequences and new_name != old_name:
        ui.notify("A group with that name already exists", type="warning")
        return
    seq_data = sequences.pop(old_name)
    sequences[new_name] = seq_data
    save_state()
    dialog.close()
    rebuild()


def _set(target: dict, key: str, value: Any, save_state: Callable):
    target[key] = value
    save_state()


def _build_survey_card(state, save_state, survey_id, rebuild_surveys):
    survey_data = state.surveys[survey_id]
    title = survey_data.get("title", survey_id)

    with ui.expansion(title, icon="quiz").classes("w-full bg-slate-800/50 border border-slate-700 rounded-2xl overflow-hidden shadow-sm hover:shadow-md transition-shadow"):
        with ui.column().classes("w-full p-6 gap-6"):
            with ui.row().classes("w-full items-center gap-4"):
                ui.input("Survey ID", value=survey_data.get("id", survey_id),
                         on_change=lambda e: _rename_survey(state, save_state, survey_id, e.value, rebuild_surveys)) \
                    .props('outlined dense rounded').classes("w-48 bg-slate-900 rounded-full")

                ui.input("Display Title", value=survey_data.get("title", ""),
                         on_change=lambda e: _set(survey_data, "title", e.value, save_state)) \
                    .props('outlined dense rounded').classes("flex-1 bg-slate-900 rounded-full")

                ui.button(icon="visibility", on_click=lambda: _preview_survey_dialog(survey_data)) \
                    .props("flat dense").classes("text-indigo-400 rounded-lg")
                ui.button(icon="delete", on_click=lambda: _remove_survey(state, save_state, survey_id, rebuild_surveys)) \
                    .props("flat dense color=rose-4").classes("rounded-lg")

            ui.textarea("Survey Context / Scenario", value=survey_data.get("context", ""),
                         on_change=lambda e: _set(survey_data, "context", e.value, save_state)) \
                .props('outlined autogrow label-color=slate-400').classes("w-full bg-slate-900/50 rounded-xl")

            ui.label("Questions").classes("text-lg font-bold text-white mt-2")
            questions_container = ui.column().classes("w-full gap-4")

            def rebuild_questions():
                questions = survey_data.get("questions", [])
                questions_container.clear()
                with questions_container:
                    for i, q in enumerate(questions):
                        _build_question_card(state, save_state, survey_id, survey_data, i, q, rebuild_questions)

                    ui.button("Add Question", icon="add",
                              on_click=lambda: _add_question(survey_data, save_state, rebuild_questions)) \
                        .props('flat color=indigo-4').classes('w-full border border-dashed border-indigo-500/20 py-4 rounded-xl')

            rebuild_questions()


def _build_question_card(state, save_state, survey_id, survey_data, q_index, question, rebuild_questions):
    q_type = question.get("type", "likert_5")
    q_id = question.get("id", f"q{q_index + 1}")
    icon = QUESTION_TYPE_ICONS.get(q_type, "help_outline")

    with ui.card().classes("w-full p-5 bg-slate-900/50 border border-slate-700/50 rounded-xl"):
        with ui.row().classes("w-full items-center gap-3 mb-4"):
            ui.badge(f"Q{q_index + 1}", color="slate-700").classes("px-2 font-mono")
            ui.icon(icon).classes("text-indigo-400")
            ui.label(QUESTION_TYPE_LABELS.get(q_type, q_type)).classes("text-slate-300 font-medium flex-1")

            with ui.row().classes("gap-1"):
                ui.button(icon="arrow_upward", on_click=lambda: _move_question(survey_data, q_index, -1, save_state, rebuild_questions)) \
                    .props("flat dense").classes("text-slate-500 hover:text-white")
                ui.button(icon="arrow_downward", on_click=lambda: _move_question(survey_data, q_index, 1, save_state, rebuild_questions)) \
                    .props("flat dense").classes("text-slate-500 hover:text-white")
                ui.button(icon="delete", on_click=lambda: _remove_question(survey_data, q_index, save_state, rebuild_questions)) \
                    .props("flat dense color=rose-4").classes("ml-2")

        with ui.row().classes("w-full gap-4"):
            ui.input("Question ID", value=q_id,
                     on_change=lambda e: _set(question, "id", e.value, save_state)) \
                .props('outlined dense rounded').classes("w-48 bg-slate-950 rounded-full")

            ui.select(
                QUESTION_TYPE_LABELS,
                value=q_type,
                on_change=lambda e: _change_question_type(e.value, question, save_state, q_type_settings),
            ).props('outlined dense rounded').classes("w-64 bg-slate-950 rounded-full")

        ui.textarea("Question Text", value=question.get("text", ""),
                     on_change=lambda e: _set(question, "text", e.value, save_state)) \
            .props('outlined autogrow').classes("w-full bg-slate-950/50 rounded-xl mt-4")

        q_type_settings = ui.column().classes("w-full mt-4 pl-4 border-l-2 border-slate-700")
        _build_question_type_ui(q_type_settings, question, save_state)


def _build_question_type_ui(container, question, save_state):
    container.clear()
    q_type = question.get("type", "likert_5")
    with container:
        if q_type in ("multiple_choice", "checkbox", "rank"):
            options = question.get("options", [])
            text = "\n".join(str(o) for o in options)
            ui.textarea(
                "Options (one per line)",
                value=text,
                on_change=lambda e: _set(question, "options", _parse_lines(e.value), save_state),
            ).props('outlined autogrow').classes("w-full bg-slate-950/30 rounded-xl")
        elif q_type == "open_text":
            with ui.row().classes("gap-4"):
                ui.number("Min words", value=question.get("min_words", 5), step=1,
                          on_change=lambda e: _set(question, "min_words", int(e.value), save_state)) \
                    .props('outlined dense').classes("w-32")
                ui.number("Max words", value=question.get("max_words", 100), step=1,
                          on_change=lambda e: _set(question, "max_words", int(e.value), save_state)) \
                    .props('outlined dense').classes("w-32")
        elif q_type == "integer":
            with ui.row().classes("gap-4"):
                ui.number("Min", value=question.get("min", 0), step=1,
                          on_change=lambda e: _set(question, "min", int(e.value), save_state)) \
                    .props('outlined dense').classes("w-32")
                ui.number("Max", value=question.get("max", 100), step=1,
                          on_change=lambda e: _set(question, "max", int(e.value), save_state)) \
                    .props('outlined dense').classes("w-32")


def _change_question_type(new_type, question, save_state, container):
    question["type"] = new_type
    if new_type in ("multiple_choice", "checkbox", "rank") and "options" not in question:
        question["options"] = ["Option 1", "Option 2"]
    elif new_type == "open_text":
        question.setdefault("min_words", 5)
        question.setdefault("max_words", 100)
    elif new_type == "integer":
        question.setdefault("min", 0)
        question.setdefault("max", 100)
    save_state()
    _build_question_type_ui(container, question, save_state)


def _add_question(survey_data, save_state, rebuild_questions):
    questions = survey_data.setdefault("questions", [])
    q_num = len(questions) + 1
    questions.append({
        "id": f"q{q_num}",
        "type": "likert_7",
        "text": "",
    })
    save_state()
    rebuild_questions()


def _remove_question(survey_data, index, save_state, rebuild_questions):
    survey_data["questions"].pop(index)
    save_state()
    rebuild_questions()


def _move_question(survey_data, index, direction, save_state, rebuild_questions):
    questions = survey_data["questions"]
    new_index = index + direction
    if 0 <= new_index < len(questions):
        questions[index], questions[new_index] = questions[new_index], questions[index]
        save_state()
        rebuild_questions()


def _remove_survey(state, save_state, survey_id, rebuild):
    del state.surveys[survey_id]
    state.study["surveys"] = [s for s in state.study.get("surveys", []) if s.get("id") != survey_id]
    for group_name in list(state.study.get("sequences", {}).keys()):
        seq = state.study["sequences"][group_name]
        state.study["sequences"][group_name] = [s for s in seq if s != survey_id]
    save_state()
    rebuild()


def _rename_survey(state, save_state, old_id, new_id, rebuild):
    if not new_id or not new_id.strip() or new_id == old_id:
        return
    new_id = new_id.strip()
    if new_id in state.surveys and new_id != old_id:
        ui.notify("A survey with that ID already exists", type="warning")
        return
    survey_data = state.surveys.pop(old_id)
    survey_data["id"] = new_id
    state.surveys[new_id] = survey_data
    for ref in state.study.get("surveys", []):
        if ref.get("id") == old_id:
            ref["id"] = new_id
    for group_name in list(state.study.get("sequences", {}).keys()):
        seq = state.study["sequences"][group_name]
        state.study["sequences"][group_name] = [new_id if s == old_id else s for s in seq]
    save_state()
    rebuild()


def _add_survey_dialog(state, save_state, rebuild):
    log.info("_add_survey_dialog called")
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Add New Survey").classes("text-xl font-bold text-white mb-2")
        ui.label("E.g. baseline, feedback, post_test").classes("text-slate-400 text-sm mb-4")
        name_input = ui.input("Survey ID").props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-4")
        title_input = ui.input("Display Title").props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Create Survey", on_click=lambda: _create_survey(
                name_input.value, title_input.value, state, save_state, dialog, rebuild
            )).props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _create_survey(survey_id, title, state, save_state, dialog, rebuild):
    log.info("_create_survey called with id='%s' title='%s'", survey_id, title)
    if not survey_id or not survey_id.strip():
        log.warning("_create_survey: empty id")
        return
    survey_id = survey_id.strip()
    if survey_id in state.surveys:
        ui.notify("Survey already exists", type="warning")
        return
    state.surveys[survey_id] = {
        "id": survey_id,
        "title": title.strip() or survey_id,
        "questions": [],
    }
    state.study.setdefault("surveys", []).append({"id": survey_id, "file": f"surveys/{survey_id}.json"})
    save_state()
    dialog.close()
    rebuild()


def _preview_survey_dialog(survey_data: dict):
    with ui.dialog().props("maximized") as dialog:
        with ui.scroll_area().classes("w-full h-full bg-slate-900"):
            with ui.column().classes("w-full max-w-2xl mx-auto p-8 gap-8"):
                ui.button(icon="close", on_click=dialog.close).props("flat round").classes("self-end text-slate-400")

                ui.label(survey_data.get("title", "Survey Preview")).classes("text-3xl font-bold text-white")

                context = survey_data.get("context", "")
                if context:
                    with ui.card().classes("w-full p-5 bg-indigo-500/10 border border-indigo-500/30 rounded-2xl"):
                        with ui.row().classes("items-center gap-2 mb-2"):
                            ui.icon("description").classes("text-indigo-400")
                            ui.label("Scenario / Context").classes("text-sm font-bold text-indigo-300")
                        ui.label(context).classes("text-slate-300 text-sm whitespace-pre-wrap")

                questions = survey_data.get("questions", [])
                if not questions:
                    ui.label("No questions defined yet.").classes("text-slate-500 italic")
                else:
                    for idx, q in enumerate(questions):
                        _build_preview_question(idx, q)

                with ui.row().classes("w-full justify-center mt-8"):
                    ui.button("Close Preview", on_click=dialog.close) \
                        .props("unelevated color=indigo-6").classes("rounded-xl px-8")
    dialog.open()


def _build_preview_question(idx: int, q: dict):
    q_type = q.get("type", "likert_5")
    q_text = q.get("text", "")

    with ui.card().classes("w-full p-6 bg-slate-800/60 border border-slate-700 rounded-2xl"):
        ui.badge(f"Q{idx + 1}", color="indigo-600").classes("px-2 mb-2")
        ui.label(q_text).classes("text-white text-lg mb-4")

        with ui.column().classes("w-full"):
            match q_type:
                case "likert_5":
                    ui.toggle(
                        {str(i): str(i) for i in range(1, 6)},
                    ).props("no-caps outline rounded segmented")
                case "likert_7":
                    ui.toggle(
                        {str(i): str(i) for i in range(1, 8)},
                    ).props("no-caps outline rounded segmented")
                case "multiple_choice":
                    options = q.get("options", [])
                    ui.radio(
                        {str(i): opt for i, opt in enumerate(options)},
                    ).props("left-label")
                case "checkbox":
                    options = q.get("options", [])
                    for opt in options:
                        ui.checkbox(opt)
                case "rank":
                    options = q.get("options", [])
                    if options:
                        ui.label("Drag to reorder (visual only)").classes("text-slate-500 text-xs mb-2")
                        for i, opt in enumerate(options):
                            with ui.row().classes("w-full items-center gap-2 p-2 bg-slate-700/40 rounded-lg mb-1"):
                                ui.icon("drag_indicator").classes("text-slate-500 text-sm")
                                ui.label(f"{i + 1}. {opt}").classes("text-slate-300 text-sm flex-1")
                case "open_text":
                    ui.textarea(placeholder="Type your response here...").props("outlined autogrow rounded").classes("w-full")
                case "yes_no":
                    ui.radio({"yes": "Yes", "no": "No"}).props("left-label")
                case "integer":
                    q_min = q.get("min", 0)
                    q_max = q.get("max", 100)
                    ui.number(placeholder=f"Enter a number ({q_min}-{q_max})", min=q_min, max=q_max) \
                        .props("outlined rounded").classes("w-48")
                case "nps":
                    ui.toggle(
                        {str(i): str(i) for i in range(0, 11)},
                    ).props("no-caps outline rounded segmented dense")
                case _:
                    ui.label(f"[{q_type}]").classes("text-slate-500 italic")
