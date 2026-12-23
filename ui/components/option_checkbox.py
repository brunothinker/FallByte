"""Reusable checkbox control with a fixed inline helper caption."""

import flet as ft

from ui.theme import get_color


def build_option_checkbox(
    label: str,
    hint: str,
    value: bool = False,
) -> tuple[ft.Checkbox, ft.Column]:
    """Builds a themed checkbox paired with a fixed helper caption below it.

    Returns:
        tuple[ft.Checkbox, ft.Column]: The raw checkbox (to read ``.value``) and
        the layout column containing both the checkbox and its hint text.
    """
    checkbox = ft.Checkbox(
        label=label,
        value=value,
        active_color=get_color("primary"),
        check_color="#FFFFFF",
    )
    block = ft.Column(
        spacing=0,
        tight=True,
        controls=[
            checkbox,
            ft.Container(
                padding=ft.Padding(left=34, right=0, top=0, bottom=0),
                content=ft.Text(
                    hint,
                    size=11,
                    color=get_color("subtext"),
                ),
            ),
        ],
    )
    return checkbox, block
