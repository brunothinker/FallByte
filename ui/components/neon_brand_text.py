import flet as ft

from ui.theme import get_color


def build_neon_brand_title(
    value: str,
    size: float,
    glow_intensity: float = 0.28,
    align_left: bool = False,
) -> ft.Container:
    """Renders brand text with a soft primary shadow without clipping."""
    primary = get_color("primary")
    content_alignment = (
        ft.Alignment.CENTER_LEFT if align_left else ft.Alignment.CENTER
    )

    label = ft.Text(
        value,
        size=size,
        weight=ft.FontWeight.BOLD,
        color=primary,
        text_align=ft.TextAlign.LEFT if align_left else ft.TextAlign.CENTER,
        max_lines=1,
        overflow=ft.TextOverflow.ELLIPSIS,
        style=ft.TextStyle(
            shadow=[
                ft.BoxShadow(
                    spread_radius=1,
                    blur_radius=size * 0.85,
                    color=ft.Colors.with_opacity(glow_intensity, primary),
                    offset=ft.Offset(0, 2),
                ),
            ],
        ),
    )

    return ft.Container(
        content=label,
        alignment=content_alignment,
        padding=(
            ft.Padding.symmetric(vertical=4)
            if align_left
            else ft.Padding.symmetric(horizontal=12, vertical=4)
        ),
    )
