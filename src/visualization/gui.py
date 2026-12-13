"""Tkinter 2D graphical visualizer for Fly-in drone simulations."""

from collections.abc import Callable
import math
import tkinter as tk

from src.models import DroneNetwork, Zone, ZoneType
from src.parser.exceptions import FlyInError
from src.simulation import SimulationResult, TurnRecord
from src.visualization.base import BaseVisualizer


class TkinterVisualizer(BaseVisualizer):
    """Interactive 2D Tkinter Canvas animation of the drone network.

    Supports play/pause, step forward/backward, reset, speed control,
    color-coded zones, connection capacity labels, and live drone badges
    (including mid-connection restricted transit positions).
    """

    _CANVAS_WIDTH: int = 1040
    _CANVAS_HEIGHT: int = 620
    _PADDING: int = 75
    _NODE_RADIUS: int = 24
    _BG_COLOR: str = "#0f172a"
    _PANEL_BG: str = "#1e293b"
    _TEXT_COLOR: str = "#f8fafc"
    _MUTED_TEXT: str = "#94a3b8"

    def __init__(self, delay_ms: int = 850) -> None:
        """Initialize the Tkinter visualizer.

        Args:
            delay_ms: Initial animation delay between turns in milliseconds.
        """
        self._delay_ms: int = max(100, delay_ms)
        self._current_turn: int = 0
        self._playing: bool = False
        self._after_id: str | None = None
        self._network: DroneNetwork | None = None
        self._result: SimulationResult | None = None
        self._coords: dict[str, tuple[float, float]] = {}

        self._root: tk.Tk | None = None
        self._canvas: tk.Canvas | None = None
        self._status_label: tk.Label | None = None
        self._moves_label: tk.Label | None = None
        self._play_button: tk.Button | None = None
        self._speed_scale: tk.Scale | None = None

    def render(
        self, network: DroneNetwork, result: SimulationResult
    ) -> None:
        """Open the Tkinter window and animate the simulation.

        Args:
            network: Parsed DroneNetwork graph.
            result: Completed SimulationResult to visualize.

        Raises:
            FlyInError: If Tkinter cannot initialize a graphical display.
        """
        self._network = network
        self._result = result
        self._current_turn = 0
        self._playing = False
        self._coords = self._compute_screen_coordinates(network)

        try:
            root = tk.Tk()
        except tk.TclError as exc:
            raise FlyInError(
                f"Cannot open Tkinter GUI (no display available): {exc}"
            ) from exc

        self._root = root
        root.title(
            f"Fly-in Simulation — {network.nb_drones} Drones | "
            f"{result.total_turns} Turns"
        )
        root.configure(bg=self._BG_COLOR)
        root.resizable(False, False)

        self._build_ui(root)
        self._draw_frame()
        root.mainloop()

    def _build_ui(self, root: tk.Tk) -> None:
        """Build the top bar, graph canvas, transcript bar, and controls."""
        top_bar = tk.Frame(root, bg=self._PANEL_BG, pady=8, padx=14)
        top_bar.pack(fill=tk.X)

        self._status_label = tk.Label(
            top_bar,
            text="",
            bg=self._PANEL_BG,
            fg=self._TEXT_COLOR,
            font=("Helvetica", 12, "bold"),
        )
        self._status_label.pack(side=tk.LEFT)

        legend = tk.Label(
            top_bar,
            text="R = Restricted (2 turns) | P = Priority | X = Blocked",
            bg=self._PANEL_BG,
            fg=self._MUTED_TEXT,
            font=("Helvetica", 10),
        )
        legend.pack(side=tk.RIGHT)

        self._canvas = tk.Canvas(
            root,
            width=self._CANVAS_WIDTH,
            height=self._CANVAS_HEIGHT,
            bg=self._BG_COLOR,
            highlightthickness=0,
        )
        self._canvas.pack(padx=10, pady=8)

        self._moves_label = tk.Label(
            root,
            text="",
            bg=self._PANEL_BG,
            fg="#38bdf8",
            font=("Courier", 10),
            pady=6,
            padx=12,
            wraplength=self._CANVAS_WIDTH - 24,
            justify=tk.LEFT,
        )
        self._moves_label.pack(fill=tk.X, padx=10, pady=(0, 6))

        controls = tk.Frame(root, bg=self._PANEL_BG, pady=8, padx=12)
        controls.pack(fill=tk.X)

        self._make_button(
            controls, "Reset", self._on_reset
        ).pack(side=tk.LEFT, padx=4)
        self._make_button(
            controls, "Prev", self._on_prev
        ).pack(side=tk.LEFT, padx=4)

        self._play_button = self._make_button(
            controls, "Play", self._on_toggle_play
        )
        self._play_button.pack(side=tk.LEFT, padx=4)

        self._make_button(
            controls, "Next", self._on_next
        ).pack(side=tk.LEFT, padx=4)

        tk.Label(
            controls,
            text="Delay (ms):",
            bg=self._PANEL_BG,
            fg=self._MUTED_TEXT,
            font=("Helvetica", 10),
        ).pack(side=tk.RIGHT, padx=(10, 4))

        self._speed_scale = tk.Scale(
            controls,
            from_=150,
            to=2000,
            orient=tk.HORIZONTAL,
            bg=self._PANEL_BG,
            fg=self._TEXT_COLOR,
            highlightthickness=0,
            length=180,
            command=self._on_speed_change,
        )
        self._speed_scale.set(self._delay_ms)
        self._speed_scale.pack(side=tk.RIGHT)

    def _make_button(
        self,
        parent: tk.Frame,
        text: str,
        command: Callable[[], None],
    ) -> tk.Button:
        """Create a consistently styled control button."""
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg="#334155",
            fg=self._TEXT_COLOR,
            activebackground="#475569",
            activeforeground=self._TEXT_COLOR,
            relief=tk.FLAT,
            padx=12,
            pady=5,
            font=("Helvetica", 10, "bold"),
        )

    def _compute_screen_coordinates(
        self, network: DroneNetwork
    ) -> dict[str, tuple[float, float]]:
        """Map integer (x, y) map coordinates onto canvas pixel coordinates."""
        xs = [zone.x for zone in network.zones]
        ys = [zone.y for zone in network.zones]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)

        span_x = max_x - min_x
        span_y = max_y - min_y
        usable_w = self._CANVAS_WIDTH - 2 * self._PADDING
        usable_h = self._CANVAS_HEIGHT - 2 * self._PADDING

        coords: dict[str, tuple[float, float]] = {}
        for zone in network.zones:
            px = (
                self._CANVAS_WIDTH / 2.0
                if span_x == 0
                else self._PADDING + ((zone.x - min_x) / span_x) * usable_w
            )
            py = (
                self._CANVAS_HEIGHT / 2.0
                if span_y == 0
                else self._PADDING + ((max_y - zone.y) / span_y) * usable_h
            )
            coords[zone.name] = (px, py)
        return coords

    def _draw_frame(self) -> None:
        """Redraw the entire graph and drone positions for _current_turn."""
        if (
            self._canvas is None
            or self._network is None
            or self._result is None
            or self._status_label is None
            or self._moves_label is None
        ):
            return

        canvas = self._canvas
        network = self._network
        result = self._result
        canvas.delete("all")

        turn_record: TurnRecord | None = (
            result.turns[self._current_turn - 1]
            if self._current_turn > 0
            else None
        )

        self._draw_connections(canvas, network, turn_record)
        self._draw_zones(canvas, network, turn_record)
        self._draw_drones(canvas, network, turn_record)

        delivered = (
            turn_record.delivered_count if turn_record is not None else 0
        )
        self._status_label.config(
            text=(
                f"Turn {self._current_turn} / {result.total_turns}   |   "
                f"Delivered: {delivered} / {network.nb_drones}"
            )
        )
        if turn_record is None:
            self._moves_label.config(
                text="Initial state: all drones at start_hub."
            )
        else:
            line = turn_record.format_line() or "(no movements)"
            self._moves_label.config(
                text=f"Turn {turn_record.turn_number}: {line}"
            )

    def _draw_connections(
        self,
        canvas: tk.Canvas,
        network: DroneNetwork,
        turn_record: TurnRecord | None,
    ) -> None:
        """Draw all graph edges with live usage highlighting."""
        for conn in network.connections:
            x1, y1 = self._coords[conn.zone_a]
            x2, y2 = self._coords[conn.zone_b]
            used = (
                turn_record.connection_usage.get(conn.name, 0)
                if turn_record is not None
                else 0
            )
            line_color = "#38bdf8" if used > 0 else "#475569"
            line_width = 4 if used > 0 else 2
            canvas.create_line(
                x1, y1, x2, y2, fill=line_color, width=line_width
            )

            if conn.max_link_capacity > 1 or used > 0:
                mx = (x1 + x2) / 2.0
                my = (y1 + y2) / 2.0 - 10.0
                label = f"{used}/{conn.max_link_capacity}"
                canvas.create_text(
                    mx,
                    my,
                    text=label,
                    fill="#cbd5e1",
                    font=("Helvetica", 8, "bold"),
                )

    def _draw_zones(
        self,
        canvas: tk.Canvas,
        network: DroneNetwork,
        turn_record: TurnRecord | None,
    ) -> None:
        """Draw all zones with color metadata, type badges, and occupancy."""
        r = self._NODE_RADIUS
        for zone in network.zones:
            cx, cy = self._coords[zone.name]
            fill_hex = self.resolve_hex_color(zone.color)
            outline_color, outline_width = self._zone_outline(zone)

            if zone.is_start or zone.is_end:
                canvas.create_oval(
                    cx - r - 4,
                    cy - r - 4,
                    cx + r + 4,
                    cy + r + 4,
                    outline="#f8fafc",
                    width=2,
                )

            canvas.create_oval(
                cx - r,
                cy - r,
                cx + r,
                cy + r,
                fill=fill_hex,
                outline=outline_color,
                width=outline_width,
            )

            if zone.zone_type is ZoneType.BLOCKED:
                canvas.create_line(
                    cx - 10, cy - 10, cx + 10, cy + 10, fill="#0f172a", width=3
                )
                canvas.create_line(
                    cx - 10, cy + 10, cx + 10, cy - 10, fill="#0f172a", width=3
                )
            elif zone.is_restricted:
                canvas.create_text(
                    cx, cy, text="R", fill="#0f172a",
                    font=("Helvetica", 10, "bold")
                )
            elif zone.is_priority:
                canvas.create_text(
                    cx, cy, text="P", fill="#0f172a",
                    font=("Helvetica", 10, "bold")
                )

            occ = self._zone_occupancy_at(zone, network, turn_record)
            cap_str = (
                "inf" if zone.has_unlimited_capacity else str(zone.max_drones)
            )
            canvas.create_text(
                cx,
                cy + r + 13,
                text=f"{zone.name} ({occ}/{cap_str})",
                fill=self._TEXT_COLOR,
                font=("Helvetica", 8, "bold"),
            )

    def _draw_drones(
        self,
        canvas: tk.Canvas,
        network: DroneNetwork,
        turn_record: TurnRecord | None,
    ) -> None:
        """Draw drone badges on their current zones or restricted links."""
        positions: dict[str, list[int]] = {}
        if turn_record is None:
            positions[network.start_zone.name] = list(
                range(1, network.nb_drones + 1)
            )
        else:
            for drone_id, loc in turn_record.drone_positions.items():
                positions.setdefault(loc, []).append(drone_id)

        conn_by_name = {c.name: c for c in network.connections}

        for location, drone_ids in positions.items():
            if location in self._coords:
                cx, cy = self._coords[location]
                self._draw_drone_cluster(canvas, cx, cy, drone_ids, False)
            elif location in conn_by_name:
                conn = conn_by_name[location]
                x1, y1 = self._coords[conn.zone_a]
                x2, y2 = self._coords[conn.zone_b]
                mx = (x1 + x2) / 2.0
                my = (y1 + y2) / 2.0
                self._draw_drone_cluster(canvas, mx, my, drone_ids, True)

    def _draw_drone_cluster(
        self,
        canvas: tk.Canvas,
        cx: float,
        cy: float,
        drone_ids: list[int],
        in_transit: bool,
    ) -> None:
        """Render one or more drone badges cleanly around a center point."""
        badge_fill = "#facc15" if in_transit else "#ffffff"
        count = len(drone_ids)
        if count > 4:
            self._draw_single_badge(
                canvas, cx, cy - 26, f"{count}D", badge_fill
            )
            return

        for idx, drone_id in enumerate(drone_ids):
            if count == 1:
                dx, dy = 0.0, -26.0 if not in_transit else 0.0
            else:
                angle = (2.0 * math.pi * idx) / count - math.pi / 2.0
                dx = 22.0 * math.cos(angle)
                dy = 22.0 * math.sin(angle)
            self._draw_single_badge(
                canvas, cx + dx, cy + dy, f"D{drone_id}", badge_fill
            )

    def _draw_single_badge(
        self,
        canvas: tk.Canvas,
        x: float,
        y: float,
        text: str,
        fill: str,
    ) -> None:
        """Draw a compact rounded drone badge."""
        r = 11
        canvas.create_oval(
            x - r, y - r, x + r, y + r,
            fill=fill, outline="#0f172a", width=2
        )
        canvas.create_text(
            x, y, text=text, fill="#0f172a", font=("Helvetica", 7, "bold")
        )

    @staticmethod
    def _zone_outline(zone: Zone) -> tuple[str, int]:
        """Return (outline_color, line_width) based on zone type."""
        if zone.is_restricted:
            return ("#f97316", 4)
        if zone.is_priority:
            return ("#22d3ee", 3)
        if not zone.is_passable:
            return ("#ef4444", 3)
        return ("#e2e8f0", 2)

    @staticmethod
    def _zone_occupancy_at(
        zone: Zone,
        network: DroneNetwork,
        turn_record: TurnRecord | None,
    ) -> int:
        """Return drone count in `zone` at the displayed turn."""
        if turn_record is None:
            return network.nb_drones if zone.is_start else 0
        return turn_record.zone_occupancy.get(zone.name, 0)

    def _on_reset(self) -> None:
        """Stop playback and return to Turn 0."""
        self._stop_playback()
        self._current_turn = 0
        self._draw_frame()

    def _on_prev(self) -> None:
        """Step one turn backward."""
        self._stop_playback()
        if self._current_turn > 0:
            self._current_turn -= 1
            self._draw_frame()

    def _on_next(self) -> None:
        """Step one turn forward."""
        self._stop_playback()
        if self._result is not None and (
            self._current_turn < self._result.total_turns
        ):
            self._current_turn += 1
            self._draw_frame()

    def _on_toggle_play(self) -> None:
        """Toggle automatic turn-by-turn playback."""
        if self._playing:
            self._stop_playback()
            return
        if self._result is None:
            return
        if self._current_turn >= self._result.total_turns:
            self._current_turn = 0
        self._playing = True
        if self._play_button is not None:
            self._play_button.config(text="Pause")
        self._schedule_next_tick()

    def _on_speed_change(self, raw_value: str) -> None:
        """Update playback interval from the speed slider."""
        self._delay_ms = int(float(raw_value))

    def _schedule_next_tick(self) -> None:
        """Schedule the next animation frame if playing."""
        if self._root is None or not self._playing:
            return
        self._after_id = self._root.after(self._delay_ms, self._on_tick)

    def _on_tick(self) -> None:
        """Advance one turn during playback."""
        if not self._playing or self._result is None:
            return
        if self._current_turn < self._result.total_turns:
            self._current_turn += 1
            self._draw_frame()
            self._schedule_next_tick()
        else:
            self._stop_playback()

    def _stop_playback(self) -> None:
        """Cancel any scheduled playback timer."""
        self._playing = False
        if self._root is not None and self._after_id is not None:
            self._root.after_cancel(self._after_id)
            self._after_id = None
        if self._play_button is not None:
            self._play_button.config(text="Play")
