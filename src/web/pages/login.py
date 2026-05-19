from __future__ import annotations

from nicegui import app, ui

from src.web.auth import authenticate, is_authenticated


@ui.page("/login")
def login_page():
    ui.query('body').style('background: radial-gradient(circle at top right, #1e293b, #0f172a); min-height: 100vh;')
    ui.dark_mode(True)

    if is_authenticated(app.storage.user):
        ui.navigate.to("/")
        return

    with ui.card().classes("absolute-center w-full max-w-sm p-8 shadow-2xl").style("background: rgba(30, 41, 59, 0.7); backdrop-filter: blur(10px); border: 1px solid rgba(255,255,255,0.1); border-radius: 1rem;"):
        with ui.column().classes("w-full items-center gap-1"):
            ui.icon("analytics", size="3rem").classes("text-indigo-400 q-mb-md")
            ui.label("Survey Gen").classes("text-2xl font-bold tracking-tight text-white")
            ui.label("Enter password to access the platform").classes("text-slate-400 text-sm q-mb-lg")

        password_input = ui.input(
            "Password",
            password=True,
        ).props('rounded outlined').classes("w-full").on("keydown.enter", lambda: handle_login(password_input))
        
        password_input.on('keydown.enter', lambda: handle_login(password_input))

        async def handle_login(pw_input):
            if authenticate(app.storage.user, pw_input.value):
                ui.navigate.to("/")
            else:
                ui.notify("Incorrect password", type="negative", position="top")

        ui.button("Sign In", on_click=lambda: handle_login(password_input)).props("unelevated rounded color=indigo-5").classes("w-full h-12 text-md font-bold q-mt-md")
