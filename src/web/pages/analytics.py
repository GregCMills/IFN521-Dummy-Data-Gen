from __future__ import annotations

from collections import Counter
from typing import Any

from nicegui import ui

from src.models.survey import Survey
from src.web.state import SessionState

DARK_TEXT = "#cbd5e1"
DARK_SUBTEXT = "#64748b"
DARK_GRID = "#334155"
PALETTE = [
    "#818cf8", "#6366f1", "#4f46e5", "#4338ca", "#a78bfa",
    "#c084fc", "#e879f9", "#f472b6", "#fb7185", "#f97316",
    "#fbbf24", "#a3e635", "#34d399", "#22d3ee", "#38bdf8",
]


def build_analytics(state: SessionState):
    with ui.row().classes("w-full items-center justify-between mb-4"):
        with ui.column().classes("gap-1"):
            ui.label("Analytics").classes("text-2xl font-bold text-white")
            ui.label("Visual breakdown of simulation results").classes("text-slate-400")

    if not state.results:
        with ui.column().classes("w-full items-center py-20 gap-4 text-slate-500"):
            ui.icon("bar_chart", size="4rem").classes("opacity-30")
            ui.label("No simulation data available yet.").classes("text-xl")
            ui.button("Go to Simulate", on_click=lambda: None).props("outline")
        return

    survey_ids = state.get_survey_ids()
    if not survey_ids:
        return

    surveys: dict[str, Survey] = {
        sid: Survey.from_raw(sdata) for sid, sdata in state.surveys.items()
    }

    with ui.tabs().classes("w-full bg-slate-900/30 rounded-xl p-1") as tabs:
        for sid in survey_ids:
            ui.tab(sid).classes("rounded-lg capitalize")

    with ui.tab_panels(tabs, value=survey_ids[0]).classes("bg-transparent w-full"):
        for sid in survey_ids:
            with ui.tab_panel(sid):
                _build_survey_analytics(state, surveys.get(sid), sid)


def _extract_responses(state: SessionState, survey_id: str) -> list[dict[str, Any]]:
    records = state.results
    responses = []
    for r in records:
        for sr in r.get("surveys", []):
            if sr.get("survey_id") == survey_id:
                responses.append(sr.get("responses", {}))
    return responses


def _build_survey_analytics(state: SessionState, survey: Survey | None, survey_id: str):
    if not survey:
        ui.label("Survey not found.").classes("text-slate-500")
        return

    all_responses = _extract_responses(state, survey_id)
    if not all_responses:
        ui.label("No responses for this survey.").classes("text-slate-500")
        return

    with ui.row().classes("w-full gap-3 mb-6 flex-wrap"):
        ui.badge(f"{len(all_responses)} responses", color="indigo").classes("px-3 py-1 text-sm")
        groups = set(r.get("group", "unknown") for r in state.results if any(s.get("survey_id") == survey_id for s in r.get("surveys", [])))
        if len(groups) > 1:
            ui.badge(f"{len(groups)} groups", color="teal").classes("px-3 py-1 text-sm")

    with ui.row().classes("w-full gap-4"):
        left = ui.column().classes("flex-1 gap-4")
        right = ui.column().classes("flex-1 gap-4")

    for idx, question in enumerate(survey.questions):
        values = [resp.get(question.id) for resp in all_responses if question.id in resp]
        if not values:
            continue
        container = left if idx % 2 == 0 else right
        with container:
            _build_question_card(question, values)


def _build_question_card(question, values: list[Any]):
    q_type = question.type.value
    q_label = question.text[:80] + ("..." if len(question.text) > 80 else "")

    with ui.card().classes("w-full p-5 bg-slate-800/50 border border-slate-700 rounded-2xl"):
        with ui.row().classes("w-full items-center gap-2 mb-1"):
            ui.badge(f"Q{q_label}", color="indigo-600").classes("px-2 py-0.5 text-xs")
            ui.badge(q_type, color="slate-700").classes("px-2 py-0.5 text-xs")
        ui.label(question.text).classes("text-white text-sm mb-4")

        match q_type:
            case "likert_5":
                _bar_chart(values, list(range(1, 6)), "Responses")
            case "likert_7":
                _bar_chart(values, list(range(1, 8)), "Responses")
            case "nps":
                _nps_chart(values)
            case "multiple_choice":
                _pie_chart(values)
            case "checkbox":
                _checkbox_chart(values)
            case "rank":
                _rank_chart(values, question.options)
            case "yes_no":
                _yes_no_chart(values)
            case "integer":
                _histogram_chart(values)
            case "open_text":
                _open_text_stats(values)


def _base_echart_style() -> dict:
    return {
        "backgroundColor": "transparent",
        "textStyle": {"color": DARK_TEXT},
        "toolbox": {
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
        },
    }


def _bar_chart(values: list, categories: list, y_label: str):
    counter = Counter(values)
    data = [counter.get(c, 0) for c in categories]
    option = {
        **_base_echart_style(),
        "grid": {"left": 40, "right": 20, "top": 10, "bottom": 30},
        "xAxis": {
            "type": "category",
            "data": [str(c) for c in categories],
            "name": "Score",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "axisLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT},
        },
        "yAxis": {
            "type": "value",
            "name": y_label,
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "splitLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT},
        },
        "series": [{
            "type": "bar",
            "data": data,
            "itemStyle": {
                "color": "#6366f1",
                "borderRadius": [4, 4, 0, 0],
            },
            "barMaxWidth": 48,
        }],
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
    }
    ui.echart(option).classes("w-full h-48")


def _nps_chart(values: list):
    counter = Counter(values)
    categories = list(range(0, 11))
    data = [counter.get(c, 0) for c in categories]

    promoters = sum(counter.get(c, 0) for c in range(9, 11))
    passives = sum(counter.get(c, 0) for c in range(7, 9))
    detractors = sum(counter.get(c, 0) for c in range(0, 7))
    total = len(values)
    nps_score = round(((promoters - detractors) / total) * 100) if total else 0

    with ui.row().classes("w-full gap-4 mb-2"):
        nps_color = "#22c55e" if nps_score >= 0 else "#ef4444"
        ui.label(f"NPS: {nps_score}").classes("text-2xl font-bold").style(f"color:{nps_color}")
        with ui.column().classes("gap-0 text-xs"):
            ui.label(f"Promoters (9-10): {promoters}").style("color:#22c55e")
            ui.label(f"Passives (7-8): {passives}").style("color:#fbbf24")
            ui.label(f"Detractors (0-6): {detractors}").style("color:#ef4444")

    option = {
        **_base_echart_style(),
        "grid": {"left": 40, "right": 20, "top": 10, "bottom": 30},
        "xAxis": {
            "type": "category",
            "data": [str(c) for c in categories],
            "name": "Score",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "axisLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT},
        },
        "yAxis": {
            "type": "value",
            "name": "Count",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "splitLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT},
        },
        "series": [{
            "type": "bar",
            "data": [{"value": d, "itemStyle": {"color": "#22c55e" if c >= 9 else "#fbbf24" if c >= 7 else "#ef4444"}} for c, d in zip(categories, data)],
            "barMaxWidth": 48,
            "itemStyle": {"borderRadius": [4, 4, 0, 0]},
        }],
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
    }
    ui.echart(option).classes("w-full h-48")


def _pie_chart(values: list):
    counter = Counter(values)
    total = len(values)
    pie_data = [{"value": count, "name": str(label)} for label, count in counter.most_common()]
    colors = PALETTE[:len(pie_data)]

    option = {
        **_base_echart_style(),
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
        "legend": {
            "orient": "horizontal",
            "bottom": 0,
            "textStyle": {"color": DARK_SUBTEXT, "fontSize": 11},
        },
        "series": [{
            "type": "pie",
            "radius": ["40%", "70%"],
            "center": ["50%", "45%"],
            "avoidLabelOverlap": True,
            "itemStyle": {"borderRadius": 6, "borderColor": "#1e293b", "borderWidth": 2},
            "label": {"show": False},
            "emphasis": {"label": {"show": True, "fontSize": 14, "fontWeight": "bold"}},
            "data": pie_data,
            "color": colors,
        }],
    }
    ui.echart(option).classes("w-full h-52")


def _checkbox_chart(values: list):
    counter: Counter = Counter()
    for v in values:
        if isinstance(v, list):
            counter.update(v)
        else:
            counter[str(v)] += 1

    labels = [str(k) for k, _ in counter.most_common()]
    counts = [v for _, v in counter.most_common()]
    colors = PALETTE[:len(labels)]

    option = {
        **_base_echart_style(),
        "grid": {"left": 120, "right": 40, "top": 10, "bottom": 10},
        "xAxis": {"type": "value", "name": "Count", "nameTextStyle": {"color": DARK_SUBTEXT}, "splitLine": {"lineStyle": {"color": DARK_GRID}}, "axisLabel": {"color": DARK_SUBTEXT}},
        "yAxis": {
            "type": "category",
            "data": labels,
            "name": "Options",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "axisLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT, "width": 110, "overflow": "truncate"},
        },
        "series": [{
            "type": "bar",
            "data": [{"value": c, "itemStyle": {"color": col}} for c, col in zip(counts, colors)],
            "barMaxWidth": 24,
        }],
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
    }
    ui.echart(option).classes("w-full h-48")


def _rank_chart(values: list, options: list[str]):
    rank_sums: dict[str, int] = {opt: 0 for opt in options}
    rank_counts: dict[str, int] = {opt: 0 for opt in options}

    for v in values:
        if isinstance(v, list):
            for i, item in enumerate(v):
                item_str = str(item)
                if item_str in rank_sums:
                    rank_sums[item_str] += i + 1
                    rank_counts[item_str] += 1

    avg_ranks = {}
    for opt in options:
        if rank_counts[opt] > 0:
            avg_ranks[opt] = round(rank_sums[opt] / rank_counts[opt], 2)
        else:
            avg_ranks[opt] = 0

    sorted_opts = sorted(avg_ranks.keys(), key=lambda o: avg_ranks[o])
    labels = sorted_opts
    data = [avg_ranks[o] for o in sorted_opts]
    colors = PALETTE[:len(labels)]

    option = {
        **_base_echart_style(),
        "grid": {"left": 120, "right": 40, "top": 10, "bottom": 10},
        "xAxis": {
            "type": "value",
            "name": "Avg Rank (lower = better)",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "splitLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT},
            "inverse": True,
        },
        "yAxis": {
            "type": "category",
            "data": labels,
            "name": "Options",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "axisLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT, "width": 110, "overflow": "truncate"},
        },
        "series": [{
            "type": "bar",
            "data": [{"value": d, "itemStyle": {"color": col}} for d, col in zip(data, colors)],
            "barMaxWidth": 24,
        }],
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
    }
    ui.echart(option).classes("w-full h-48")


def _yes_no_chart(values: list):
    counter = Counter()
    for v in values:
        if isinstance(v, bool):
            counter["Yes" if v else "No"] += 1
        elif isinstance(v, str):
            counter[v.capitalize()] += 1
        else:
            counter[str(v)] += 1

    pie_data = [{"value": count, "name": label} for label, count in counter.items()]
    yes_color = "#22c55e"
    no_color = "#ef4444"
    item_colors = [yes_color if d["name"] == "Yes" else no_color for d in pie_data]

    option = {
        **_base_echart_style(),
        "tooltip": {"trigger": "item", "formatter": "{b}: {c} ({d}%)"},
        "legend": {
            "orient": "horizontal",
            "bottom": 0,
            "textStyle": {"color": DARK_SUBTEXT},
        },
        "series": [{
            "type": "pie",
            "radius": ["40%", "70%"],
            "center": ["50%", "45%"],
            "itemStyle": {"borderRadius": 6, "borderColor": "#1e293b", "borderWidth": 2},
            "label": {"show": False},
            "emphasis": {"label": {"show": True, "fontSize": 14, "fontWeight": "bold"}},
            "data": pie_data,
            "color": item_colors,
        }],
    }
    ui.echart(option).classes("w-full h-44")


def _histogram_chart(values: list):
    numeric = [v for v in values if isinstance(v, (int, float))]
    if not numeric:
        ui.label("No numeric values.").classes("text-slate-500 text-sm")
        return

    min_val = min(numeric)
    max_val = max(numeric)
    if min_val == max_val:
        option = {
            **_base_echart_style(),
            "grid": {"left": 40, "right": 20, "top": 10, "bottom": 30},
            "xAxis": {"type": "category", "data": [str(min_val)], "axisLabel": {"color": DARK_SUBTEXT}},
            "yAxis": {"type": "value", "splitLine": {"lineStyle": {"color": DARK_GRID}}, "axisLabel": {"color": DARK_SUBTEXT}},
            "series": [{"type": "bar", "data": [len(numeric)], "itemStyle": {"color": "#6366f1", "borderRadius": [4, 4, 0, 0]}}],
        }
        ui.echart(option).classes("w-full h-48")
        return

    import math
    bin_count = min(max(5, math.ceil(math.sqrt(len(numeric)))), 15)
    bin_width = (max_val - min_val) / bin_count

    bins = []
    counts = []
    for i in range(bin_count):
        lo = min_val + i * bin_width
        hi = lo + bin_width
        bins.append(f"{lo:.1f}")
        counts.append(sum(1 for v in numeric if lo <= v < (hi if i < bin_count - 1 else hi + 0.001)))

    option = {
        **_base_echart_style(),
        "grid": {"left": 40, "right": 20, "top": 10, "bottom": 30},
        "xAxis": {
            "type": "category",
            "data": bins,
            "name": "Value",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "axisLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT, "rotate": 30, "fontSize": 10},
        },
        "yAxis": {
            "type": "value",
            "name": "Count",
            "nameTextStyle": {"color": DARK_SUBTEXT},
            "splitLine": {"lineStyle": {"color": DARK_GRID}},
            "axisLabel": {"color": DARK_SUBTEXT},
        },
        "series": [{
            "type": "bar",
            "data": counts,
            "itemStyle": {"color": "#6366f1", "borderRadius": [4, 4, 0, 0]},
            "barMaxWidth": 48,
        }],
        "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
    }
    ui.echart(option).classes("w-full h-48")

    with ui.row().classes("w-full gap-4 mt-1 text-xs"):
        ui.label(f"Min: {min_val}").style(f"color:{DARK_SUBTEXT}")
        ui.label(f"Max: {max_val}").style(f"color:{DARK_SUBTEXT}")
        ui.label(f"Mean: {sum(numeric)/len(numeric):.1f}").style(f"color:{DARK_SUBTEXT}")
        ui.label(f"Median: {sorted(numeric)[len(numeric)//2]}").style(f"color:{DARK_SUBTEXT}")


def _open_text_stats(values: list):
    texts = [str(v) for v in values if v]
    word_counts = [len(t.split()) for t in texts]
    avg_words = sum(word_counts) / len(word_counts) if word_counts else 0
    min_words = min(word_counts) if word_counts else 0
    max_words = max(word_counts) if word_counts else 0

    with ui.column().classes("w-full gap-2 p-4 bg-slate-900/30 rounded-xl"):
        with ui.row().classes("w-full gap-6 items-center"):
            ui.label(f"{len(texts)} responses").classes("text-lg font-bold text-white")
        with ui.row().classes("w-full gap-6 text-sm flex-wrap"):
            ui.label(f"Avg words: {avg_words:.0f}").style(f"color:{DARK_TEXT}")
            ui.label(f"Min: {min_words}").style(f"color:{DARK_SUBTEXT}")
            ui.label(f"Max: {max_words}").style(f"color:{DARK_SUBTEXT}")

        if word_counts:
            counter = Counter(word_counts)
            buckets = sorted(counter.keys())
            data = [counter.get(b, 0) for b in buckets]
            option = {
                **_base_echart_style(),
                "grid": {"left": 40, "right": 20, "top": 10, "bottom": 30},
                "xAxis": {
                    "type": "category",
                    "data": [str(b) for b in buckets],
                    "name": "Word count",
                    "nameTextStyle": {"color": DARK_SUBTEXT},
                    "axisLine": {"lineStyle": {"color": DARK_GRID}},
                    "axisLabel": {"color": DARK_SUBTEXT},
                },
                "yAxis": {
                    "type": "value",
                    "name": "Count",
                    "nameTextStyle": {"color": DARK_SUBTEXT},
                    "splitLine": {"lineStyle": {"color": DARK_GRID}},
                    "axisLabel": {"color": DARK_SUBTEXT},
                },
                "series": [{
                    "type": "bar",
                    "data": data,
                    "itemStyle": {"color": "#818cf8", "borderRadius": [4, 4, 0, 0]},
                    "barMaxWidth": 32,
                }],
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
            }
            ui.echart(option).classes("w-full h-40")
