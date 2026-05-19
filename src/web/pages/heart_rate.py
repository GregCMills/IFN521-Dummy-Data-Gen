from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path
from typing import Any, Callable

from nicegui import ui

from src.heart_rate_generator import (
    generate_heart_rate_multi_group,
    generate_single_group_csv,
    generate_single_group_resting_csv,
)
from src.models.heart_rate import (
    HeartRateGenerationConfig,
    HREvent,
)
from src.models.persona import DemographicsConfig
from src.web.state import SessionState


def _chart_toolbox() -> dict:
    return {"show": False}


GROUP_PALETTES = {
    "Group A": ["#818cf8", "#6366f1", "#4f46e5", "#4338ca", "#a78bfa"],
    "Group B": ["#34d399", "#10b981", "#059669", "#047857", "#6ee7b7"],
}


def build_heart_rate_tab(state: SessionState, save_state: Callable, panels: Any):
    ui.add_head_html('<script src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js"></script>')
    with ui.row().classes("w-full items-center justify-between mb-4"):
        with ui.column().classes("gap-1"):
            ui.label("Heart Rate Generator").classes("text-2xl font-bold text-white")
            ui.label("Generate physiologically realistic heart rate data from driving events").classes(
                "text-slate-400"
            )

    groups_state: dict[str, list[list[dict]]] = {
        name: [list(seq) for seq in sequences]
        for name, sequences in state.heart_rate_groups.items()
    }
    if not groups_state:
        groups_state = {"Group A": [[]], "Group B": [[]]}
        state.heart_rate_groups = groups_state
        save_state()

    group_names = list(groups_state.keys())
    active_group = group_names[0] if group_names else "Group A"

    with ui.row().classes("w-full items-stretch gap-6"):
        with ui.card().classes(
            "flex-1 p-6 bg-slate-800/50 border border-slate-700 shadow-xl rounded-2xl"
        ):
            ui.label("Event Sequences").classes("text-lg font-bold text-white mb-4")

            duration_val = state.heart_rate_config.get("duration_seconds", 120)

            with ui.row().classes("w-full items-center gap-4 mb-2"):
                ui.number(
                    "Duration (seconds)",
                    value=duration_val,
                    min=10,
                    max=3600,
                    on_change=lambda e: _update_config(
                        state, save_state, "duration_seconds", int(e.value)
                    ),
                ).props("outlined dense").classes("flex-1")

            groups_container = ui.column().classes("w-full gap-0")

            def rebuild_groups():
                groups_container.clear()
                current_names = list(groups_state.keys())
                if not current_names:
                    return
                nonlocal active_group
                if active_group not in current_names:
                    active_group = current_names[0]
                with groups_container:
                    with ui.row().classes("w-full items-center gap-2 mb-3"):
                        with ui.tabs().classes("flex-1 bg-slate-900/30 rounded-xl p-1") as group_tabs:
                            for name in current_names:
                                with ui.tab(name).classes("rounded-lg capitalize"):
                                    pass
                        ui.button(
                            icon="add",
                            on_click=lambda: _add_group_dialog(groups_state, state, save_state, rebuild_groups),
                        ).props("flat dense round size=sm color=indigo-400").tooltip("Add group")
                    with ui.tab_panels(group_tabs, value=active_group).classes("bg-transparent w-full"):
                        for gname in current_names:
                            with ui.tab_panel(gname):
                                with ui.row().classes("w-full items-center gap-2 mb-3"):
                                    ui.space()
                                    ui.button(
                                        icon="edit",
                                        on_click=lambda gn=gname: _rename_group_dialog(
                                            groups_state, gn, state, save_state, rebuild_groups
                                        ),
                                    ).props("flat dense size=sm").classes("text-slate-400").tooltip("Rename group")
                                    ui.button(
                                        icon="content_copy",
                                        on_click=lambda gn=gname: _clone_group(
                                            groups_state, gn, state, save_state, rebuild_groups
                                        ),
                                    ).props("flat dense size=sm").classes("text-slate-400").tooltip("Clone group")
                                    if len(current_names) > 1:
                                        ui.button(
                                            icon="delete",
                                            on_click=lambda gn=gname: _remove_group(
                                                groups_state, gn, state, save_state, rebuild_groups
                                            ),
                                        ).props("flat dense size=sm color=rose-400").tooltip("Delete group")

                                _build_sequences_for_group(groups_state, gname, state, save_state, rebuild_groups)

            rebuild_groups()

        with ui.column().classes("w-96 gap-6"):
            with ui.card().classes(
                "w-full p-6 bg-slate-800/50 border border-slate-700 shadow-xl rounded-2xl"
            ):
                ui.label("Generation Settings").classes("text-lg font-bold text-white mb-4")

                count_val = state.heart_rate_config.get("count", 50)

                ui.number(
                    "Personas per Group",
                    value=count_val,
                    min=1,
                    max=500,
                    on_change=lambda e: _update_config(
                        state, save_state, "count", int(e.value)
                    ),
                ).props("outlined dense").classes("w-full mb-2")

                ui.select(
                    list(state.demographics.keys()),
                    value=state.heart_rate_config.get(
                        "demographics_profile",
                        list(state.demographics.keys())[0] if state.demographics else None,
                    ),
                    label="Demographics Profile",
                    on_change=lambda e: _update_config(
                        state, save_state, "demographics_profile", e.value
                    ),
                ).props("outlined dense").classes("w-full mb-2")

                with ui.expansion("Advanced Parameters").classes("w-full text-slate-400"):
                    _build_advanced_settings(state, save_state)

            with ui.card().classes(
                "w-full p-6 bg-slate-800/50 border border-slate-700 shadow-xl rounded-2xl"
            ):
                generate_btn = ui.button(
                    "Generate Heart Rate Data",
                    icon="favorite",
                    on_click=lambda: handle_generate(
                        state, save_state, panels, progress_section,
                        progress_bar, status_label, generate_btn, results_container,
                    ),
                ).props("unelevated color=indigo-6").classes(
                    "w-full h-14 text-lg font-bold rounded-xl shadow-lg shadow-indigo-500/20"
                )

    progress_section = ui.card().classes(
        "w-full p-6 bg-slate-800/50 border border-slate-700 rounded-2xl mt-6"
    ).style("display:none;")
    with progress_section:
        with ui.row().classes("w-full items-center justify-between mb-4"):
            ui.label("Generating...").classes("text-lg font-bold text-white")
            status_label = ui.label("0/0").classes("text-indigo-400 font-mono")
        progress_bar = ui.linear_progress(value=0, show_value=False).props(
            "rounded height=12px color=indigo-5"
        ).classes("w-full")

    results_container = ui.column().classes("w-full gap-6 mt-6")

    if state.heart_rate_results:
        _build_results(results_container, state)


def _build_sequences_for_group(
    groups_state: dict[str, list[list[dict]]],
    group_name: str,
    state: SessionState,
    save_state: Callable,
    rebuild_groups: Callable,
):
    sequences = groups_state.get(group_name, [])

    with ui.row().classes("w-full items-center gap-2 mb-2"):
        ui.label("Sequences").classes("text-sm font-bold text-slate-400 uppercase")
        ui.button(
            "Add Sequence",
            icon="add",
            on_click=lambda: _add_sequence(groups_state, group_name, state, save_state, rebuild_groups),
        ).props("unelevated color=indigo-6 dense size=sm").classes("rounded-lg")

    for seq_idx, seq_events in enumerate(sequences):
        seq_name = _get_seq_name(state, group_name, seq_idx)

        expansion = ui.expansion(f"{seq_name} ({len(seq_events)} events)").classes(
            "w-full bg-slate-900/40 border border-slate-700/50 rounded-xl mb-2"
        ).props("dense")
        with expansion:
            with ui.row().classes("w-full items-center gap-2 mb-2"):
                ui.input(
                    value=seq_name,
                    on_change=lambda e, si=seq_idx, exp=expansion: _rename_sequence(
                        group_name, si, e.value, state, save_state, exp
                    ),
                ).props("outlined dense").classes("w-48")
                ui.button(
                    "Add Event",
                    icon="add",
                    on_click=lambda si=seq_idx: _add_event_to_seq(
                        groups_state, group_name, si, state, save_state, rebuild_groups
                    ),
                ).props("unelevated color=indigo-6 dense").classes("rounded-lg")
                ui.button(
                    "Clear",
                    icon="delete_sweep",
                    on_click=lambda si=seq_idx: _clear_seq(
                        groups_state, group_name, si, state, save_state, rebuild_groups
                    ),
                ).props("flat dense color=slate-500").classes("rounded-lg")
                ui.button(
                    icon="content_copy",
                    on_click=lambda si=seq_idx: _clone_sequence(
                        groups_state, group_name, si, state, save_state, rebuild_groups
                    ),
                ).props("flat dense size=sm").classes("text-slate-400").tooltip("Clone sequence")
                ui.space()
                if len(sequences) > 1:
                    ui.button(
                        icon="close",
                        on_click=lambda si=seq_idx: _remove_sequence(
                            groups_state, group_name, si, state, save_state, rebuild_groups
                        ),
                    ).props("flat dense size=sm color=rose-400").tooltip("Remove sequence")

            events_container = ui.column().classes("w-full gap-3")
            with events_container:
                for ev in seq_events:
                    _build_event_row(
                        ev, groups_state, group_name, seq_idx,
                        events_container, state, save_state, rebuild_groups,
                    )


def _build_event_row(
    ev: dict,
    groups_state: dict[str, list[list[dict]]],
    group_name: str,
    seq_idx: int,
    container: ui.column,
    state: SessionState,
    save_state: Callable,
    rebuild: Callable,
):
    seq_events = groups_state.get(group_name, [[]])
    events_list = seq_events[seq_idx] if seq_idx < len(seq_events) else []
    idx = next((i for i, e in enumerate(events_list) if e is ev), -1)

    with container:
        with ui.row().classes(
            "w-full items-center gap-2 p-3 bg-slate-900/50 rounded-xl border border-slate-700/50"
        ):
            amp = ev.get("stress_amplitude", 15.0)
            if amp <= 10:
                icon_name, color = "sentiment_satisfied", "emerald"
            elif amp <= 25:
                icon_name, color = "sentiment_neutral", "amber"
            else:
                icon_name, color = "sentiment_very_dissatisfied", "rose"
            ui.icon(icon_name, size="sm").classes(f"text-{color}-400")

            ui.input(
                value=ev.get("name", ""),
                placeholder="Event name",
                on_change=lambda e, i=idx: _update_event(
                    groups_state, group_name, seq_idx, i, "name", e.value, state, save_state
                ),
            ).props("outlined dense").classes("flex-1")

            ui.number(
                value=ev.get("stress_amplitude", 15.0),
                min=1.0, max=100.0, step=1.0, placeholder="5-50",
                on_change=lambda e, i=idx: _update_event(
                    groups_state, group_name, seq_idx, i, "stress_amplitude", e.value, state, save_state
                ),
            ).props("outlined dense").classes("w-28").tooltip("BPM rise: 5\u201310 mild, 10\u201325 moderate, 25\u201350 intense")

            ui.number(
                value=ev.get("time_seconds", 0), min=0, step=1,
                on_change=lambda e, i=idx: _update_event(
                    groups_state, group_name, seq_idx, i, "time_seconds", e.value, state, save_state
                ),
            ).props("outlined dense").classes("w-24")

            ui.label("s").classes("text-slate-500 text-xs")

            ui.button(
                icon="close",
                on_click=lambda _, i=idx: (
                    _remove_event_inline(groups_state, group_name, seq_idx, i, state, save_state),
                    rebuild(),
                ),
            ).props("flat dense color=rose-400").classes("rounded-lg")


def _save_groups(groups_state, state, save_state):
    state.heart_rate_groups = {k: [list(seq) for seq in v] for k, v in groups_state.items()}
    save_state()


def _get_names_state(state):
    raw = getattr(state, "heart_rate_sequence_names", None) or {}
    return {k: list(v) for k, v in raw.items()}


def _get_seqs(state, group_name):
    groups = getattr(state, "heart_rate_groups", None) or {}
    return groups.get(group_name, [[]])


def _get_seq_name(state, group_name, seq_idx):
    names = _get_names_state(state).get(group_name, [])
    if seq_idx < len(names):
        return names[seq_idx]
    return f"Sequence {seq_idx + 1}"


def _save_names(names_state, state, save_state):
    state.heart_rate_sequence_names = {k: list(v) for k, v in names_state.items()}
    save_state()


def _rename_sequence(group_name, seq_idx, new_name, state, save_state, expansion):
    names_state = _get_names_state(state)
    names = names_state.setdefault(group_name, [])
    while seq_idx >= len(names):
        names.append(f"Sequence {len(names) + 1}")
    names[seq_idx] = new_name or f"Sequence {seq_idx + 1}"
    _save_names(names_state, state, save_state)
    sequences = _get_seqs(state, group_name)
    expansion.text = f"{names[seq_idx]} ({len(sequences[seq_idx]) if seq_idx < len(sequences) else 0} events)"


def _add_sequence(groups_state, group_name, state, save_state, rebuild):
    sequences = groups_state.setdefault(group_name, [])
    sequences.append([])
    names_state = _get_names_state(state)
    names = names_state.setdefault(group_name, [])
    names.append(f"Sequence {len(sequences)}")
    _save_names(names_state, state, save_state)
    _save_groups(groups_state, state, save_state)
    rebuild()


def _remove_sequence(groups_state, group_name, seq_idx, state, save_state, rebuild):
    sequences = groups_state.get(group_name, [])
    if len(sequences) > 1 and 0 <= seq_idx < len(sequences):
        sequences.pop(seq_idx)
        names_state = _get_names_state(state)
        names = names_state.get(group_name, [])
        if seq_idx < len(names):
            names.pop(seq_idx)
        _save_names(names_state, state, save_state)
    _save_groups(groups_state, state, save_state)
    rebuild()


def _clone_sequence(groups_state, group_name, seq_idx, state, save_state, rebuild):
    import copy
    sequences = groups_state.get(group_name, [])
    if 0 <= seq_idx < len(sequences):
        sequences.insert(seq_idx + 1, copy.deepcopy(sequences[seq_idx]))
        names_state = _get_names_state(state)
        names = names_state.setdefault(group_name, [])
        src_name = names[seq_idx] if seq_idx < len(names) else f"Sequence {seq_idx + 1}"
        names.insert(seq_idx + 1, f"{src_name} (copy)")
        state.heart_rate_sequence_names = {k: list(v) for k, v in names_state.items()}
    _save_groups(groups_state, state, save_state)
    rebuild()


def _add_event_to_seq(groups_state, group_name, seq_idx, state, save_state, rebuild):
    sequences = groups_state.setdefault(group_name, [[]])
    while seq_idx >= len(sequences):
        sequences.append([])
    events = sequences[seq_idx]
    last_time = max((ev.get("time_seconds", 0) for ev in events), default=0) + 15
    events.append({"name": "", "stress_amplitude": 15.0, "time_seconds": last_time})
    _save_groups(groups_state, state, save_state)
    rebuild()


def _clear_seq(groups_state, group_name, seq_idx, state, save_state, rebuild):
    sequences = groups_state.get(group_name, [[]])
    if seq_idx < len(sequences):
        sequences[seq_idx] = []
    _save_groups(groups_state, state, save_state)
    rebuild()


def _remove_event_inline(groups_state, group_name, seq_idx, ev_idx, state, save_state):
    sequences = groups_state.get(group_name, [[]])
    if seq_idx < len(sequences):
        events = sequences[seq_idx]
        if 0 <= ev_idx < len(events):
            events.pop(ev_idx)
    _save_groups(groups_state, state, save_state)


def _update_event(groups_state, group_name, seq_idx, ev_idx, key, value, state, save_state):
    sequences = groups_state.get(group_name, [[]])
    if seq_idx < len(sequences):
        events = sequences[seq_idx]
        if 0 <= ev_idx < len(events):
            events[ev_idx][key] = value
    _save_groups(groups_state, state, save_state)


def _add_group_dialog(groups_state, state, save_state, rebuild):
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Add Heart Rate Group").classes("text-xl font-bold text-white mb-4")
        name_input = ui.input("Group Name").props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Create", on_click=lambda: _create_group(
                name_input.value, groups_state, state, save_state, dialog, rebuild
            )).props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _create_group(name, groups_state, state, save_state, dialog, rebuild):
    if not name or not name.strip():
        return
    name = name.strip()
    if name in groups_state:
        ui.notify("Group already exists", type="warning")
        return
    groups_state[name] = [[]]
    _save_groups(groups_state, state, save_state)
    dialog.close()
    rebuild()


def _rename_group_dialog(groups_state, old_name, state, save_state, rebuild):
    with ui.dialog() as dialog, ui.card().classes("p-6 bg-slate-800 w-96 rounded-2xl border border-slate-700"):
        ui.label("Rename Group").classes("text-xl font-bold text-white mb-4")
        name_input = ui.input("New Name", value=old_name).props('outlined rounded').classes("w-full bg-slate-900 rounded-full mb-6")
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=dialog.close).props("flat color=slate-400")
            ui.button("Rename", on_click=lambda: _do_rename_group(
                old_name, name_input.value, groups_state, state, save_state, dialog, rebuild
            )).props("unelevated color=indigo-6").classes("rounded-xl")
    dialog.open()


def _do_rename_group(old_name, new_name, groups_state, state, save_state, dialog, rebuild):
    if not new_name or not new_name.strip() or new_name.strip() == old_name:
        dialog.close()
        return
    new_name = new_name.strip()
    if new_name in groups_state:
        ui.notify("Group already exists", type="warning")
        return
    seqs = groups_state.pop(old_name)
    groups_state[new_name] = seqs
    _save_groups(groups_state, state, save_state)
    dialog.close()
    rebuild()


def _remove_group(groups_state, group_name, state, save_state, rebuild):
    if len(groups_state) <= 1:
        ui.notify("Must have at least one group", type="warning")
        return
    del groups_state[group_name]
    _save_groups(groups_state, state, save_state)
    rebuild()


def _clone_group(groups_state, group_name, state, save_state, rebuild):
    import copy
    new_name = f"{group_name} (copy)"
    suffix = 2
    while new_name in groups_state:
        new_name = f"{group_name} (copy {suffix})"
        suffix += 1
    groups_state[new_name] = copy.deepcopy(groups_state.get(group_name, [[]]))
    _save_groups(groups_state, state, save_state)
    ui.notify(f"Cloned as '{new_name}'", type="positive")
    rebuild()


def _update_config(state, save_state, key, value):
    state.heart_rate_config[key] = value
    save_state()


def _build_advanced_settings(state, save_state):
    cfg = state.heart_rate_config
    for label, key, val, step, mn, mx in [
        ("Sample Rate (Hz)", "sample_rate_hz", cfg.get("sample_rate_hz", 1.0), 0.5, 0.1, 50.0),
        ("Noise σ (BPM)", "noise_sigma", cfg.get("noise_sigma", 2.0), 0.5, None, None),
        ("RSA Amplitude (BPM)", "rsa_amplitude", cfg.get("rsa_amplitude", 4.0), 0.5, None, None),
        ("Mayer Wave Amplitude (BPM)", "mayer_amplitude", cfg.get("mayer_amplitude", 2.0), 0.5, None, None),
        ("Rise Rate (β)", "rise_rate", cfg.get("rise_rate", 0.3), 0.05, None, None),
        ("Decay Rate (α)", "decay_rate", cfg.get("decay_rate", 0.05), 0.01, None, None),
        ("Onset Delay (s)", "onset_delay", cfg.get("onset_delay", 2.0), 0.5, None, None),
    ]:
        ui.number(
            label, value=val, step=step, min=mn, max=mx,
            on_change=lambda e, k=key: _update_config(state, save_state, k, e.value),
        ).props("outlined dense").classes("w-full mt-2")


async def handle_generate(
    state, save_state, panels, progress_section, progress_bar,
    status_label, generate_btn, results_container,
):
    progress_section.style("display:block;")
    generate_btn.disable()
    progress_bar.set_value(0)
    status_label.text = "Initializing..."

    completed_steps = 0

    def on_progress(group, sequence, completed, total):
        nonlocal completed_steps
        completed_steps += 1
        progress_bar.set_value(completed_steps / total_sequences if total_sequences > 0 else 0)
        status_label.text = f"{group} / {sequence}: {completed}/{total} personas"

    try:
        has_events = False
        for sequences in state.heart_rate_groups.values():
            for seq in sequences:
                if seq:
                    has_events = True
                    break
        if not has_events:
            ui.notify("Add at least one event before generating.", type="warning")
            return

        groups_events: dict[str, list[list[HREvent]]] = {}
        sequence_names: dict[str, list[str]] = {}
        total_sequences = 0

        for gname, sequences in state.heart_rate_groups.items():
            parsed_seqs = []
            names = []
            for si, raw_events in enumerate(sequences):
                seq_name = f"Sequence {si + 1}"
                if raw_events:
                    parsed_seqs.append([
                        HREvent(
                            name=ev.get("name", "Event"),
                            stress_amplitude=float(ev.get("stress_amplitude", 15.0)),
                            time_seconds=float(ev.get("time_seconds", 0)),
                        )
                        for ev in raw_events
                    ])
                    names.append(seq_name)
                    total_sequences += 1
            if parsed_seqs:
                groups_events[gname] = parsed_seqs
                sequence_names[gname] = names

        hr_config = _build_config(state)
        profile_name = state.heart_rate_config.get(
            "demographics_profile",
            list(state.demographics.keys())[0] if state.demographics else None,
        )
        demo_data = state.demographics.get(profile_name, {})
        demographics = DemographicsConfig.from_raw(demo_data)
        count_per_group = int(state.heart_rate_config.get("count", 50))

        result = generate_heart_rate_multi_group(
            demographics_config=demographics,
            groups=groups_events,
            config=hr_config,
            count_per_group=count_per_group,
            sequence_names=sequence_names,
            on_progress=on_progress,
        )

        all_events = []
        total_records = 0
        for batch in result.groups:
            all_events.extend(ev.model_dump() for ev in batch.events)
            total_records += len(batch.records)

        state.heart_rate_results = {
            "events": all_events,
            "config": result.groups[0].config.model_dump() if result.groups else {},
            "total_records": total_records,
        }
        state._hr_batch_result = result
        save_state()

        ui.notify(
            f"Generated {total_records} data points across {total_sequences} sequences",
            type="positive", icon="check_circle",
        )

        results_container.clear()
        with results_container:
            _build_results(results_container, state)

    except Exception as e:
        ui.notify(f"Error: {e}", type="negative")
    finally:
        generate_btn.enable()


def _build_config(state) -> HeartRateGenerationConfig:
    cfg = state.heart_rate_config
    return HeartRateGenerationConfig(
        duration_seconds=int(cfg.get("duration_seconds", 120)),
        sample_rate_hz=float(cfg.get("sample_rate_hz", 1.0)),
        noise_sigma=float(cfg.get("noise_sigma", 2.0)),
        rsa_amplitude=float(cfg.get("rsa_amplitude", 4.0)),
        rsa_freq_hz=float(cfg.get("rsa_freq_hz", 0.25)),
        mayer_amplitude=float(cfg.get("mayer_amplitude", 2.0)),
        rise_rate=float(cfg.get("rise_rate", 0.3)),
        decay_rate=float(cfg.get("decay_rate", 0.05)),
        onset_delay=float(cfg.get("onset_delay", 2.0)),
    )


def _build_results(container, state):
    with container:
        results = state.heart_rate_results
        if not results:
            return

        with ui.row().classes("w-full items-center justify-between"):
            with ui.column().classes("gap-1"):
                ui.label("Generation Results").classes("text-2xl font-bold text-white")
                batch = getattr(state, "_hr_batch_result", None)
                seq_count = len(batch.groups) if batch else 0
                ui.label(
                    f"{results.get('total_records', 0)} data points, "
                    f"{len(results.get('events', []))} events across {seq_count} sequences"
                ).classes("text-slate-400")
            ui.button(
                "Download All", icon="download",
                on_click=lambda: _download_all(batch),
            ).props("unelevated color=indigo-6").classes("rounded-lg")

        batch = getattr(state, "_hr_batch_result", None)
        if not batch:
            return

        current_group = None
        for b in batch.groups:
            if b.group_name != current_group:
                current_group = b.group_name
                ui.label(f"── {current_group} ──").classes(
                    "text-lg font-bold text-white mt-6 mb-2"
                )

            with ui.card().classes(
                "w-full p-5 mb-4 bg-slate-800/50 border border-slate-700 rounded-2xl"
            ):
                with ui.row().classes("w-full items-center justify-between mb-3"):
                    ui.label(f"{b.sequence_name}").classes("text-md font-bold text-white")
                    with ui.row().classes("gap-2"):
                        ui.button(
                            "Timeseries CSV", icon="download",
                            on_click=lambda batch_b=b: _download_batch_timeseries(batch_b),
                        ).props("outline dense").classes("text-indigo-400")
                        ui.button(
                            "Resting HR CSV", icon="download",
                            on_click=lambda batch_b=b: _download_batch_resting(batch_b),
                        ).props("outline dense").classes("text-indigo-400")

                with ui.row().classes("w-full gap-6"):
                    resting = {str(k): v for k, v in b.resting_rates.items()}
                    if resting:
                        rates = list(resting.values())
                        with ui.row().classes("w-full gap-6"):
                            _stat_card("Mean", f"{sum(rates)/len(rates):.1f}", "bpm", "indigo")
                            _stat_card("Min", f"{min(rates):.1f}", "bpm", "emerald")
                            _stat_card("Max", f"{max(rates):.1f}", "bpm", "rose")
                            _stat_card("N", str(len(rates)), "personas", "slate")

                _build_event_timeline(b.events)
            _build_timeseries_preview(b, state)


def _stat_card(label, value, unit, color):
    with ui.column().classes("items-center gap-0 p-2 bg-slate-900/30 rounded-xl flex-1"):
        ui.label(value).classes(f"text-xl font-bold text-{color}-400 font-mono leading-none")
        ui.label(f"{label} ({unit})").classes("text-[10px] text-slate-500 uppercase leading-none")


def _build_event_timeline(events):
    if not events:
        ui.label("No events defined.").classes("text-slate-500 text-sm")
        return
    for ev in events:
        if isinstance(ev, dict):
            amp, name, ts = ev.get("stress_amplitude", 15.0), ev.get("name", "Event"), ev.get("time_seconds", 0)
        else:
            amp, name, ts = ev.stress_amplitude, ev.name, ev.time_seconds
        color = "#22c55e" if amp <= 10 else "#fbbf24" if amp <= 25 else "#ef4444"
        with ui.row().classes("w-full items-center gap-3 p-2 border-b border-slate-700/30"):
            ui.badge(f"{ts:.0f}s", color="slate-700").classes("px-2 py-0.5 text-xs font-mono")
            ui.icon("circle", size="xs").style(f"color:{color}")
            ui.label(name).classes("text-white text-sm flex-1")
            ui.badge(f"{amp:.0f} BPM", color="slate-600").classes("px-2 py-0.5 text-xs font-mono")


def _build_timeseries_preview(batch_result, state):
    with ui.card().classes(
        "w-full p-5 bg-slate-800/50 border border-slate-700 rounded-2xl"
    ) as preview_card:
        with ui.row().classes("w-full items-center justify-between mb-3"):
            title = f"{batch_result.group_name} — {batch_result.sequence_name} (first 5 personas)"
            ui.label(title).classes("text-md font-bold text-white")
            with ui.row().classes("items-center gap-4"):
                with ui.row().classes("items-center gap-2"):
                    ui.label("Smooth").classes("text-xs text-slate-400 uppercase")
                    ui.switch(
                        value=state.heart_rate_config.get("smooth", True),
                        on_change=lambda e: (_update_config(state, lambda: None, "smooth", e.value), render_chart.refresh())
                    ).props("dense")
                ui.select(
                    {100: "100 pts", 200: "200 pts", 500: "500 pts", 1000: "1000 pts", 0: "Original"},
                    value=state.heart_rate_config.get("preview_downsample", 200),
                    on_change=lambda e: (_update_config(state, lambda: None, "preview_downsample", e.value), render_chart.refresh())
                ).props("outlined dense").classes("w-32 bg-slate-900")

        @ui.refreshable
        def render_chart():
            cfg = state.heart_rate_config
            smooth = cfg.get("smooth", True)
            downsample_limit = cfg.get("preview_downsample", 200)
            PALETTE = GROUP_PALETTES.get(batch_result.group_name, ["#818cf8", "#6366f1", "#4f46e5", "#4338ca", "#a78bfa"])

            from collections import defaultdict
            by_persona = defaultdict(list)
            for r in batch_result.records:
                by_persona[r.subject_id].append((r.timestamp_seconds, r.heart_rate_bpm))

            preview_ids = sorted(by_persona.keys())[:5]
            series = []
            for i, pid in enumerate(preview_ids):
                data = by_persona[pid]
                if downsample_limit > 0 and len(data) > downsample_limit:
                    downsampled = data[:: max(1, len(data) // downsample_limit)]
                else:
                    downsampled = data
                series.append({
                    "type": "line",
                    "name": f"Persona {pid}",
                    "data": [[t, hr] for t, hr in downsampled],
                    "smooth": smooth,
                    "showSymbol": False,
                    "lineStyle": {"width": 1.5, "color": PALETTE[i % len(PALETTE)]},
                    "itemStyle": {"color": PALETTE[i % len(PALETTE)]},
                })

            mark_lines = [
                {"xAxis": ev.time_seconds, "label": {"show": True, "formatter": ev.name}}
                for ev in batch_result.events
            ]

            option = {
                "backgroundColor": "transparent",
                "textStyle": {"color": "#cbd5e1"},
                "legend": {"textStyle": {"color": "#64748b", "fontSize": 11}, "bottom": 0},
                "grid": {"left": 50, "right": 20, "top": 20, "bottom": 50},
                "xAxis": {"type": "value", "name": "Time (s)", "nameTextStyle": {"color": "#64748b"},
                          "axisLine": {"lineStyle": {"color": "#334155"}}, "axisLabel": {"color": "#64748b"}, "splitLine": {"show": False}},
                "yAxis": {"type": "value", "name": "HR (BPM)", "nameTextStyle": {"color": "#64748b"},
                          "axisLine": {"lineStyle": {"color": "#334155"}}, "axisLabel": {"color": "#64748b"},
                          "splitLine": {"lineStyle": {"color": "#334155"}}},
                "series": series,
                "tooltip": {"trigger": "axis", "axisPointer": {"type": "none"}},
                "toolbox": _chart_toolbox(),
            }
            if mark_lines and series:
                option["series"][0]["markLine"] = {
                    "symbol": "none",
                    "lineStyle": {"color": "#f97316", "type": "dashed", "width": 1},
                    "label": {"color": "#f97316", "fontSize": 10, "position": "insideEndTop"},
                    "data": mark_lines,
                }
            ui.echart(option).classes("w-full h-80")

        render_chart()


def _download_batch_timeseries(batch):
    content = generate_single_group_csv(batch)
    safe_group = batch.group_name.lower().replace(" ", "_")
    safe_seq = batch.sequence_name.lower().replace(" ", "_")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as f:
        f.write(content.encode("utf-8"))
        ui.download(f.name, filename=f"hr_timeseries_{safe_group}_{safe_seq}.csv")


def _download_batch_resting(batch):
    content = generate_single_group_resting_csv(batch)
    safe_group = batch.group_name.lower().replace(" ", "_")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".csv") as f:
        f.write(content.encode("utf-8"))
        ui.download(f.name, filename=f"hr_resting_{safe_group}.csv")


def _download_all(batch):
    if not batch or not batch.groups:
        return

    resting_done: set[str] = set()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
        for b in batch.groups:
            safe_group = b.group_name.lower().replace(" ", "_")
            safe_seq = b.sequence_name.lower().replace(" ", "_")

            if safe_group not in resting_done:
                resting_done.add(safe_group)
                resting_csv = generate_single_group_resting_csv(b)
                zf.writestr(f"hr_resting_{safe_group}.csv", resting_csv)

            timeseries_csv = generate_single_group_csv(b)
            zf.writestr(f"hr_timeseries_{safe_group}_{safe_seq}.csv", timeseries_csv)

    tmp.close()
    ui.download(tmp.name, filename="heart_rate_data.zip")
