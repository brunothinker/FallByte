import flet as ft

from ui.theme import get_color


def build_neon_brand_title(
    value: str,
    size: float,
    glow_intensity: float = 0.28,
    align_left: bool = False,
) -> ft.Container:
    """Renders brand text with a soft primary shadow without a solid pill background."""
    primary = get_color("primary")

    # The text line is taller than the font size (Segoe UI is ~1.33x), so the
    # box needs enough vertical room or descenders ("y", "g", "p") get clipped.
    box_height = size * 1.6
    glow_base_height = size * 1.25

    content_alignment = (
        ft.Alignment.CENTER_LEFT if align_left else ft.Alignment.CENTER
    )

    label = ft.Text(
        value,
        size=size,
        weight=ft.FontWeight.BOLD,
        color=primary,
        text_align=ft.TextAlign.LEFT if align_left else ft.TextAlign.CENTER,
        max_lines=1 if align_left else 2,
        overflow=ft.TextOverflow.ELLIPSIS,
    )

    glow_halo = ft.Container(
        height=glow_base_height * 0.65,
        border_radius=glow_base_height,
        padding=ft.Padding.symmetric(horizontal=4 if align_left else 16),
        content=ft.Text(
            value,
            size=size,
            weight=ft.FontWeight.BOLD,
            color=ft.Colors.TRANSPARENT,
            max_lines=1 if align_left else 2,
            overflow=ft.TextOverflow.ELLIPSIS,
        ),
        shadow=[
            ft.BoxShadow(
                spread_radius=0,
                blur_radius=size * 0.95,
                color=ft.Colors.with_opacity(glow_intensity, primary),
                offset=ft.Offset(0, 2),
            ),
        ],
    )

    return ft.Container(
        content=ft.Stack(
            height=box_height,
            alignment=content_alignment,
            controls=[
                glow_halo,
                ft.Container(
                    height=box_height,
                    content=label,
                    alignment=content_alignment,
                    padding=(
                        ft.Padding.zero()
                        if align_left
                        else ft.Padding.symmetric(horizontal=12)
                    ),
                ),
            ],
        ),
        alignment=content_alignment,
    )
