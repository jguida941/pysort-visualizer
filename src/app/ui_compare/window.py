from __future__ import annotations

import contextlib
import csv
import random
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PyQt6.QtCore import QSettings, QSignalBlocker, Qt, QTimer
from PyQt6.QtGui import QAction, QHideEvent, QShowEvent
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.algos.registry import INFO, REGISTRY, load_all_algorithms
from app.core.base import AlgorithmVisualizerBase
from app.core.run import ArrayTextError, Dataset, format_values, parse_values
from app.presets import DEFAULT_PRESET_KEY, generate_dataset, get_presets
from app.ui_compare.controller import CompareController
from app.ui_shared.constants import APP_NAME, ORG_NAME
from app.ui_shared.design_system import SPACING, theme_for_settings
from app.ui_shared.pane import Pane
from app.ui_shared.pending_edit import PendingEdit
from app.ui_shared.professional_theme import apply_app_theme
from app.ui_shared.save_path import with_ending
from app.ui_shared.seed_field import SeedField
from app.ui_shared.settings import read_int

load_all_algorithms()

def _cap_card_height(card: QFrame) -> None:
    """Stop a control card from stretching, without ever clipping its contents.

    These rows were pinned with a flat ``setMaximumHeight(50)``. The tallest
    control in them is the outlined "Show values" QToolButton, whose sizeHint is
    36px, and the card needs 61px to seat that: 8+8 layout margins *plus* a 5px
    QFrame frameWidth and the frame's own 4/5 contents margins. At 50 the button
    was squeezed to 25px and Qt sliced its pill border and label -- at EVERY
    window width, which is why the clipping looked unrelated to resizing.

    Capping at the card's own sizeHint keeps the row from growing while
    guaranteeing it can never crush a child again, and it re-derives itself if
    the font, padding or frame style ever changes.
    """
    card.setMaximumHeight(card.sizeHint().height())


@dataclass(slots=True)
class _SideState:
    slot: str
    name: str
    visualizer: AlgorithmVisualizerBase
    details_button: QToolButton
    splitter: QSplitter
    detail_area: QScrollArea
    title_label: QLabel | None = None

    @property
    def pane(self) -> Pane:
        return self.visualizer.pane

    @property
    def transport(self):
        return self.visualizer.transport


class CompareView(QWidget):
    """Two-pane compare mode with dedicated controls."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("compare_root")
        self._settings = QSettings(ORG_NAME, APP_NAME)
        self._dataset = Dataset(preset=DEFAULT_PRESET_KEY)  # what both panes show
        self._status_prefix = ""

        algo_names = sorted(INFO.keys())
        if not algo_names:
            raise RuntimeError("No sorting algorithms are registered.")
        left_default = algo_names[0]
        right_default = algo_names[1] if len(algo_names) > 1 else algo_names[0]

        self._left = self._make_side("left", left_default)
        self._right = self._make_side("right", right_default)
        self._controller = CompareController(self._left.transport, self._right.transport)

        self._build_ui(algo_names)
        # The fields replace the dataset 1.5 seconds after the last edit.
        self._edit = PendingEdit(self._field_texts, self._on_edit_paused, self)
        self._seed = SeedField(self.seed_edit)
        self._restore_settings()
        # Restoring a preset or seed is not a user edit. Do not replace a
        # freshly started run or open a delayed dialog from a previous view.
        self._edit.applied()
        self._sync_controls()
        self._apply_theme_to_panes("dark")

    # ------------------------------------------------------------------ dataset --

    @property
    def _input_debounce_timer(self) -> QTimer:
        return self._edit.timer

    @property
    def _dataset_ready(self) -> bool:
        """Whether the panes show what the fields ask for."""
        return bool(self._dataset.values) and not self._edit.waiting

    @property
    def _current_array(self) -> list[int] | None:
        return list(self._dataset.values) if self._dataset_ready else None

    @_current_array.setter
    def _current_array(self, values: list[int]) -> None:
        self._load(Dataset(tuple(values)))

    @property
    def _current_preset(self) -> str:
        return self._dataset.preset

    @property
    def _current_seed(self) -> int | None:
        return self._dataset.seed

    def _field_texts(self) -> tuple[str, ...]:
        preset = str(self.preset_combo.currentData())
        return self.array_edit.text(), preset, self.seed_edit.text()

    def _load(self, dataset: Dataset) -> None:
        """Give both panes the same new dataset. Every new array comes through here."""
        self._dataset = dataset
        with QSignalBlocker(self.array_edit):
            self.array_edit.setText(format_values(dataset.values))
        self._edit.applied()
        self._prime_panes()

    def _prime_panes(self) -> None:
        for state in (self._left, self._right):
            self._prime(state)
            state.pane.set_hud_visible(not state.details_button.isChecked())
            state.pane.toggle_details(state.details_button.isChecked())
            state.pane.set_show_values(self.show_values_check.isChecked())
        self._update_status()
        self._sync_controls()

    def _prime(self, state: _SideState) -> None:
        data = self._dataset
        if data.values:
            state.visualizer.prime_external_run(list(data.values), data.preset, data.seed)
        state.transport.set_capability("true_total", state.visualizer.total_steps_known())

    def _settle_edit(self) -> None:
        """Show what the fields ask for. Raises ``ValueError`` for text that cannot be used."""
        typed = parse_values(self.array_edit.text(), self._left.visualizer.cfg.max_n)
        if typed and (self._edit.asks_for(0) or not self._dataset.values):
            self._load(Dataset(typed))
        else:
            self._generate()

    def _on_edit_paused(self) -> None:
        try:
            self._settle_edit()
        except ArrayTextError:
            pass  # still typing; Start and Step explain it
        except ValueError as exc:
            self._error(str(exc))

    def hideEvent(self, event: QHideEvent | None) -> None:
        super().hideEvent(event)
        self._edit.timer.stop()

    def showEvent(self, event: QShowEvent | None) -> None:
        super().showEvent(event)
        self._edit.note()

    # ------------------------------------------------------------------ side setup --

    @property
    def left_pane(self) -> Pane:
        return self._left.pane

    @property
    def right_pane(self) -> Pane:
        return self._right.pane

    @property
    def controller(self) -> CompareController:
        return self._controller

    def _make_side(self, slot: str, algo_name: str) -> _SideState:
        info = INFO[algo_name]
        viz = AlgorithmVisualizerBase(
            algo_info=info,
            algo_func=REGISTRY[algo_name],
            show_controls=False,
        )

        detail_widget: QWidget
        if viz.right_panel is not None:
            detail_widget = viz.right_panel
            detail_widget.setParent(None)
            detail_widget.setVisible(True)
        else:
            placeholder = QLabel("No details available")
            placeholder.setWordWrap(True)
            detail_widget = QWidget()
            layout = QVBoxLayout(detail_widget)
            layout.addWidget(placeholder)
            layout.addStretch(1)

        # Text-only flat toggle: the icon is removed entirely so it reads as a
        # quiet text button, not a second iconographic control (§S1.8b-2). The
        # #details_toggle QSS rule keeps it flat until checked.
        details_btn = QToolButton()
        details_btn.setText("Details")
        details_btn.setCheckable(True)
        details_btn.setChecked(False)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setVisible(False)
        scroll.setWidget(detail_widget)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(viz)
        splitter.addWidget(scroll)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        splitter.setSizes([1_000_000, 0])

        state = _SideState(
            slot=slot,
            name=algo_name,
            visualizer=viz,
            details_button=details_btn,
            splitter=splitter,
            detail_area=scroll,
        )

        self._follow(viz)
        details_btn.toggled.connect(lambda checked, st=state: self._on_toggle_details(st, checked))

        viz.pane.set_hud_visible(True)
        viz.pane.toggle_details(False)
        return state

    def _follow(self, viz: AlgorithmVisualizerBase) -> None:
        """Keep the shared controls in step with a pane, whatever moves it."""
        viz.pane.finished.connect(lambda: self._on_pane_finished(viz))
        viz.pane.running_changed.connect(self._sync_controls)
        viz.pane.stepped.connect(self._sync_controls)

    # ------------------------------------------------------------------ UI build --

    def _build_ui(self, algo_names: list[str]) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)  # Reduced margins for more space
        root.setSpacing(8)  # Reduced spacing for more compactness

        # Keep controls visible by default - no separate hide button needed

        # Create vertical layout for two control panels WITHOUT gap
        self.controls_container = QWidget()
        self.controls_container.setObjectName("controls_container")
        controls_layout = QVBoxLayout(self.controls_container)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(0)  # NO SPACING between panels

        # Build two separate panels
        self.dataset_card = self._build_dataset_card(algo_names)
        self.transport_card = self._build_transport_card()

        controls_layout.addWidget(self.dataset_card)
        controls_layout.addWidget(self.transport_card)

        root.addWidget(self.controls_container)

        # Remove redundant status strip - we can see the algorithms already

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._compose_pane(self._left))
        splitter.addWidget(self._compose_pane(self._right))
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        root.addWidget(splitter, 1)

        note = QLabel(
            "Shortcuts: Space to pause/resume, Left/Right to step. Click a pane to focus its shortcuts."
        )
        note.setObjectName("compare_hint")
        root.addWidget(note)
        self._refresh_controller()

    def _build_dataset_card(self, algo_names: list[str]) -> QFrame:
        """Build dataset control card."""
        card = self._make_card()
        card.setObjectName("dataset_card")

        layout = QHBoxLayout(card)
        layout.setContentsMargins(SPACING["sm"], SPACING["xs"], SPACING["sm"], SPACING["xs"])
        layout.setSpacing(SPACING["sm"])

        # Algorithm selectors
        lbl_left = QLabel("Left:")
        lbl_left.setObjectName("control_label")
        self.left_combo = QComboBox()
        self.left_combo.setObjectName("algo_selector")
        for name in algo_names:
            self.left_combo.addItem(name, name)
        self.left_combo.setCurrentText(self._left.name)

        lbl_right = QLabel("Right:")
        lbl_right.setObjectName("control_label")
        self.right_combo = QComboBox()
        self.right_combo.setObjectName("algo_selector")
        for name in algo_names:
            self.right_combo.addItem(name, name)
        self.right_combo.setCurrentText(self._right.name)

        # Array input
        lbl_array = QLabel("Array:")
        lbl_array.setObjectName("control_label")
        self.array_edit = QLineEdit()
        self.array_edit.setObjectName("array_input")
        self.array_edit.setPlaceholderText("e.g., 5,2,9,1,5,6")

        # Preset
        lbl_preset = QLabel("Preset:")
        lbl_preset.setObjectName("control_label")
        self.preset_combo = QComboBox()
        self.preset_combo.setObjectName("preset_selector")
        for preset in get_presets():
            self.preset_combo.addItem(preset.label, preset.key)

        # Seed
        lbl_seed = QLabel("Seed:")
        lbl_seed.setObjectName("control_label")
        self.seed_edit = QLineEdit()
        self.seed_edit.setObjectName("seed_input")
        self.seed_edit.setPlaceholderText("auto")
        self.seed_edit.setFixedWidth(100)

        # Generate button
        self.generate_button = QPushButton("Generate")
        self.generate_button.setObjectName("generate_button")

        # Add all to layout
        layout.addWidget(lbl_left)
        layout.addWidget(self.left_combo, 1)
        layout.addWidget(lbl_right)
        layout.addWidget(self.right_combo, 1)
        layout.addWidget(lbl_array)
        layout.addWidget(self.array_edit, 2)
        layout.addWidget(lbl_preset)
        layout.addWidget(self.preset_combo, 1)
        layout.addWidget(lbl_seed)
        layout.addWidget(self.seed_edit)
        layout.addWidget(self.generate_button)

        # Connect signals
        self.left_combo.currentIndexChanged.connect(self._on_left_algo_changed)
        self.right_combo.currentIndexChanged.connect(self._on_right_algo_changed)
        self.generate_button.clicked.connect(self._on_generate_clicked)
        self.array_edit.textChanged.connect(lambda: self._edit.note(0))
        self.preset_combo.currentIndexChanged.connect(lambda: self._edit.note(1))
        self.seed_edit.textChanged.connect(lambda: self._edit.note(2))

        _cap_card_height(card)
        return card

    def _build_transport_card(self) -> QFrame:
        """Build transport control card."""
        card = self._make_card()
        card.setObjectName("transport_card")

        layout = QHBoxLayout(card)
        layout.setContentsMargins(SPACING["sm"], SPACING["xs"], SPACING["sm"], SPACING["xs"])
        layout.setSpacing(SPACING["sm"])

        # Transport buttons
        self.start_button = QPushButton("Start")
        self.start_button.setObjectName("transport_button")
        self.pause_button = QPushButton("Pause")
        self.pause_button.setObjectName("transport_button")
        self.reset_button = QPushButton("Reset")
        self.reset_button.setObjectName("transport_button")
        self.step_back_button = QPushButton("Step back")
        self.step_back_button.setToolTip("Step backward (Left Arrow)")
        self.step_back_button.setObjectName("transport_button")
        self.step_forward_button = QPushButton("Step forward")
        self.step_forward_button.setToolTip("Step forward (Right Arrow)")
        self.step_forward_button.setObjectName("transport_button")
        self.benchmark_button = QPushButton("Benchmark")
        self.benchmark_button.setObjectName("transport_button")

        # FPS controls
        fps_label = QLabel("FPS:")
        fps_label.setObjectName("control_label")
        self.fps_slider = QSlider(Qt.Orientation.Horizontal)
        cfg = self._left.visualizer.cfg
        self.fps_slider.setRange(cfg.fps_min, cfg.fps_max)
        self.fps_slider.setValue(cfg.fps_default)
        self.fps_slider.setFixedWidth(140)

        self.fps_spin = QSpinBox()
        self.fps_spin.setRange(cfg.fps_min, cfg.fps_max)
        self.fps_spin.setValue(cfg.fps_default)
        self.fps_spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.fps_spin.setFixedWidth(50)
        self.fps_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Show values — a checkable QToolButton (not a QCheckBox) so the shared
        # QToolButton:checked rule (surface_raised + accent border + accent text)
        # styles the checked state with zero new QSS and the solid-accent check
        # indicator disappears (§S1.8c-1). Same slot + QSettings wiring below.
        self.show_values_check = QToolButton()
        self.show_values_check.setText("Show values")
        self.show_values_check.setCheckable(True)
        self.show_values_check.setObjectName("show_values_toggle")

        # Collapse button
        self.controls_toggle = QPushButton("▼ Hide")
        self.controls_toggle.setCheckable(True)
        self.controls_toggle.setToolTip("Toggle dataset controls visibility")
        self.controls_toggle.setObjectName("transport_button")
        self.controls_toggle.setFixedWidth(80)
        self.controls_toggle.toggled.connect(self._on_controls_toggled)

        # A click leaves the focus where it is, so the keys keep their meaning.
        for button in (
            self.start_button,
            self.pause_button,
            self.reset_button,
            self.step_back_button,
            self.step_forward_button,
            self.benchmark_button,
        ):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)

        # Add to layout
        layout.addWidget(self.start_button)
        layout.addWidget(self.pause_button)
        layout.addWidget(self.reset_button)
        layout.addWidget(self.step_back_button)
        layout.addWidget(self.step_forward_button)
        layout.addWidget(self.benchmark_button)
        # Split the slack 3:1 around the FPS group instead of parking it hard
        # right, so the group sits in from the edge while Show values / Hide stay
        # flush right where they were.
        layout.addStretch(3)
        layout.addWidget(fps_label)
        layout.addWidget(self.fps_slider)
        layout.addWidget(self.fps_spin)
        layout.addStretch(1)
        layout.addWidget(self.show_values_check)
        layout.addWidget(self.controls_toggle)

        # Connect signals
        self.start_button.clicked.connect(self._on_start_clicked)
        self.pause_button.clicked.connect(self._on_pause_clicked)
        self.reset_button.clicked.connect(self._on_reset_clicked)
        self.step_forward_button.clicked.connect(self._on_step_forward)
        self.step_back_button.clicked.connect(self._on_step_back)
        self.fps_slider.valueChanged.connect(self._on_fps_changed)
        self.fps_spin.valueChanged.connect(self._on_fps_changed)
        self.show_values_check.toggled.connect(self._on_show_values_toggled)
        self.benchmark_button.clicked.connect(self._on_benchmark_clicked)

        _cap_card_height(card)
        return card


    def _compose_pane(self, state: _SideState) -> QWidget:
        container = QWidget()
        container.setObjectName("compare_pane_container")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(SPACING["xs"], SPACING["xs"], SPACING["xs"], SPACING["xs"])
        layout.setSpacing(SPACING["xs"])

        # Simple header with just title and details toggle
        header_row = QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        header_row.setSpacing(SPACING["xs"])

        title = QLabel(state.name)
        title.setObjectName("compare_pane_title")
        state.title_label = title

        # Style the details button properly
        state.details_button.setObjectName("details_toggle")
        state.details_button.setToolTip("Toggle algorithm details panel")

        header_row.addWidget(title)
        header_row.addStretch(1)
        header_row.addWidget(state.details_button)
        layout.addLayout(header_row)

        # Main visualization area
        layout.addWidget(state.splitter, 1)

        # Setup focus handling for the canvas
        canvas = getattr(state.visualizer, "canvas", None)
        if canvas is not None:
            canvas.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            old_mouse = canvas.mousePressEvent

            def _focus_then_forward(event):  # type: ignore
                canvas.setFocus()
                if callable(old_mouse):
                    old_mouse(event)

            canvas.mousePressEvent = _focus_then_forward  # type: ignore

        return container

    def _make_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("compare_card")
        card.setFrameShape(QFrame.Shape.StyledPanel)
        card.setFrameShadow(QFrame.Shadow.Raised)
        return card

    # ------------------------------------------------------------------ state restoration --

    def _restore_settings(self) -> None:
        preset_key = self._settings.value("compare/preset", DEFAULT_PRESET_KEY)
        if isinstance(preset_key, bytes):
            preset_key = preset_key.decode()
        idx = self.preset_combo.findData(preset_key)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)

        seed = self._settings.value("compare/seed", "")
        if seed not in (None, ""):
            automatic = read_int(self._settings, "compare/seed_automatic", 0)
            self._seed.restore(str(seed), bool(automatic))

        left_algo = self._settings.value("compare/left", self._left.name)
        right_algo = self._settings.value("compare/right", self._right.name)
        self._set_combo_value(self.left_combo, left_algo)
        self._set_combo_value(self.right_combo, right_algo)

        fps = read_int(self._settings, "compare/fps", 24)
        self._sync_fps(fps)

        show_values = bool(read_int(self._settings, "compare/show_values", 0))
        self.show_values_check.setChecked(show_values)
        for state in (self._left, self._right):
            state.pane.set_show_values(show_values)

        left_hud = bool(read_int(self._settings, "compare/left/hud_visible", 1))
        right_hud = bool(read_int(self._settings, "compare/right/hud_visible", 1))

        for state, hud_visible in ((self._left, left_hud), (self._right, right_hud)):
            state.details_button.blockSignals(True)
            state.details_button.setChecked(not hud_visible)
            state.details_button.blockSignals(False)
            self._set_detail_state(state, not hud_visible, persist=False)

        self._update_status()

    # ------------------------------------------------------------------ helpers --

    def _set_combo_value(self, combo: QComboBox, value: str | None) -> None:
        if isinstance(value, bytes):
            value = value.decode()
        if not value:
            return
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _sync_fps(self, fps: int) -> None:
        for widget in (self.fps_slider, self.fps_spin):
            widget.blockSignals(True)
            widget.setValue(fps)
            widget.blockSignals(False)
        self._left.visualizer.set_fps(fps)
        self._right.visualizer.set_fps(fps)

    def _refresh_controller(self) -> None:
        self._controller.left = self._left.transport
        self._controller.right = self._right.transport

    def _sync_controls(self, _change: object = None) -> None:
        """Enable what the panes allow, by the rules of the Single Visualizer."""
        idle = not self._controller.is_running()
        fields = (self.array_edit, self.preset_combo, self.seed_edit, self.generate_button)
        if not idle and self.focusWidget() in fields:
            self.setFocus()  # Qt would hand the focus to Start, and Space would press it
        for field in fields:
            field.setEnabled(idle)
        panes = (self._left.pane, self._right.pane)
        self.step_back_button.setEnabled(any(pane.step_index() for pane in panes))

    def _apply_theme_to_panes(self, theme: str) -> None:
        for viz in (self._left.visualizer, self._right.visualizer):
            viz.apply_theme(theme)

    def _update_status(self) -> None:
        # Status info removed - it's redundant
        pass

    # ------------------------------------------------------------------ detail toggles --

    def _set_detail_state(
        self, state: _SideState, show_details: bool, *, persist: bool = True
    ) -> None:
        state.detail_area.setVisible(show_details)
        state.pane.toggle_details(show_details)
        state.pane.set_hud_visible(not show_details)
        if show_details:
            state.splitter.setSizes([3_000_000, 1_000_000])
        else:
            state.splitter.setSizes([1_000_000, 0])
        if persist:
            self._settings.setValue(f"compare/{state.slot}/hud_visible", int(not show_details))

    def _on_toggle_details(self, state: _SideState, checked: bool) -> None:
        self._set_detail_state(state, checked, persist=True)

    def _on_controls_toggled(self, hidden: bool) -> None:
        # Toggle only the dataset card visibility
        self.dataset_card.setVisible(not hidden)
        self.controls_toggle.setText("▲ Show" if hidden else "▼ Hide")
        self.controls_toggle.setToolTip("Show dataset controls" if hidden else "Hide dataset controls")


    # ------------------------------------------------------------------ slots --

    @staticmethod
    def _on_pane_finished(viz: AlgorithmVisualizerBase) -> None:
        viz.transport.set_capability("true_total", viz.total_steps_known())

    def _on_left_algo_changed(self, index: int) -> None:
        algo = self.left_combo.itemData(index)
        if not algo:
            return
        self._replace_visualizer(self._left, str(algo))
        self._settings.setValue("compare/left", algo)

    def _on_right_algo_changed(self, index: int) -> None:
        algo = self.right_combo.itemData(index)
        if not algo:
            return
        self._replace_visualizer(self._right, str(algo))
        self._settings.setValue("compare/right", algo)

    def _replace_visualizer(self, state: _SideState, algo_name: str) -> None:
        old_viz = state.visualizer
        splitter = state.splitter
        top_widget = splitter.widget(0)
        if top_widget is not None:
            top_widget.setParent(None)
        old_viz.deleteLater()
        info = INFO[algo_name]
        viz = AlgorithmVisualizerBase(
            algo_info=info,
            algo_func=REGISTRY[algo_name],
            show_controls=False,
        )
        detail_widget: QWidget
        if viz.right_panel is not None:
            detail_widget = viz.right_panel
            detail_widget.setParent(None)
            detail_widget.setVisible(True)
        else:
            detail_widget = QWidget()
            layout = QVBoxLayout(detail_widget)
            notice = QLabel("Details unavailable for this algorithm.")
            notice.setWordWrap(True)
            layout.addWidget(notice)
            layout.addStretch(1)
        state.detail_area.takeWidget()
        state.detail_area.setWidget(detail_widget)
        state.detail_area.setVisible(state.details_button.isChecked())
        splitter.insertWidget(0, viz)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        if state.detail_area.isVisible():
            splitter.setSizes([3_000_000, 1_000_000])
        else:
            splitter.setSizes([1_000_000, 0])

        state.visualizer = viz
        state.name = algo_name

        # Re-establish focus management for the new visualizer
        viz.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        # Store the old mouse press event handler
        old_mouse_press = viz.mousePressEvent

        def handle_mouse_press(event):
            # Find the parent CompareWindow
            parent = self.parent()
            while parent and not isinstance(parent, CompareWindow):
                parent = parent.parent()
            if parent and hasattr(parent, "_on_pane_clicked"):
                parent._on_pane_clicked(state.slot, event)
            # Call original handler
            if callable(old_mouse_press):
                old_mouse_press(event)

        viz.mousePressEvent = handle_mouse_press

        self._follow(viz)

        # Restore the active/inactive pane border on the fresh visualizer —
        # the old widget carried the styleSheet, the replacement starts blank
        # (Wave-2 review round-2 finding).
        parent = self.parent()
        while parent is not None and not isinstance(parent, CompareWindow):
            parent = parent.parent()
        if parent is not None and hasattr(parent, "_update_focus_indicator"):
            parent._update_focus_indicator()

        if state.title_label is not None:
            state.title_label.setText(algo_name)
        with contextlib.suppress(TypeError):
            state.details_button.toggled.disconnect()
        state.details_button.toggled.connect(
            lambda checked, st=state: self._on_toggle_details(st, checked)
        )

        viz.set_fps(self.fps_slider.value())
        theme = self._settings.value("ui/theme", "dark")
        if isinstance(theme, bytes):
            theme = theme.decode()
        viz.apply_theme(theme if isinstance(theme, str) else "dark")
        self._refresh_controller()
        self._prime_panes()  # another sort is another comparison: both panes start again

    def _on_generate_clicked(self) -> None:
        try:
            self._generate()
        except Exception as exc:
            self._error(str(exc))

    def _generate(self) -> None:
        preset_key = self.preset_combo.currentData()
        if not isinstance(preset_key, str):
            preset_key = DEFAULT_PRESET_KEY
        seed = self._seed.take()
        cfg = self._left.visualizer.cfg
        array = generate_dataset(
            preset_key, cfg.default_n, cfg.min_val, cfg.max_val, random.Random(seed)
        )
        self._load(Dataset(tuple(array), preset_key, seed))
        # Saved last, so that a refused request leaves the saved array as it was.
        self._settings.setValue("compare/preset", preset_key)
        self._settings.setValue("compare/seed", seed)
        self._settings.setValue("compare/seed_automatic", int(self._seed.automatic))

    # Public helper for tests/automation --------------------------------

    def prepare_dataset(self, array: list[int]) -> None:
        self._load(Dataset(tuple(array)))

    def toggle_details_for_side(self, side: str, on: bool) -> None:
        state = self._left if side.lower() == "left" else self._right
        state.details_button.setChecked(on)

    def _ensure_dataset(self) -> bool:
        """Use a waiting edit now. Explain it if the text cannot be used."""
        if not self._dataset_ready:
            try:
                self._settle_edit()
            except ValueError as exc:
                self._error(str(exc))
        return self._dataset_ready

    def _on_start_clicked(self) -> None:
        if not self._ensure_dataset():
            return
        self._controller.play()
        self._update_status()

    def _on_pause_clicked(self) -> None:
        # Pausing needs nothing. Going on, or starting, uses what the fields say.
        if self._controller.is_running() or self._ensure_dataset():
            self._controller.toggle_pause()

    def _on_reset_clicked(self) -> None:
        self._controller.reset()
        self._prime_panes()

    def _on_step_forward(self) -> None:
        if not self._ensure_dataset():
            return
        self._controller.step_forward()

    def _on_step_back(self) -> None:
        if not self._ensure_dataset():
            return
        self._controller.step_back()

    def _on_fps_changed(self, value: int) -> None:
        sender = self.sender()
        for widget in (self.fps_slider, self.fps_spin):
            if widget is not sender:
                widget.blockSignals(True)
                widget.setValue(value)
                widget.blockSignals(False)
        self._settings.setValue("compare/fps", value)
        self._left.visualizer.set_fps(value)
        self._right.visualizer.set_fps(value)

    def _on_show_values_toggled(self, checked: bool) -> None:
        self._settings.setValue("compare/show_values", int(checked))
        for state in (self._left, self._right):
            state.pane.set_show_values(checked)

    def _collect_benchmark_row(self, state: _SideState, context: str) -> list | None:
        if state.visualizer is None or not self._dataset_ready:
            return None
        return state.visualizer.get_last_run_benchmark_row(context=context)

    def _on_benchmark_clicked(self) -> None:
        rows: list[list[str | int | float]] = []
        missing: list[str] = []
        for context, state in (("left", self._left), ("right", self._right)):
            row = self._collect_benchmark_row(state, context)
            if row:
                rows.append(row)
            else:
                missing.append(state.name)
        if missing:
            details = ", ".join(missing)
            QMessageBox.warning(
                self,
                "Compare Benchmark",
                f"Wait for sorting and CPU measurements to finish on {details}.",
            )
            return

        target = self._prompt_benchmark_path()
        if target is None:
            return

        try:
            header = AlgorithmVisualizerBase.benchmark_header()
            with target.open("w", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(header)
                writer.writerows(rows)
            self._show_message(
                QMessageBox.Icon.Information,
                "Compare Benchmark",
                f"Wrote {len(rows)} rows to {target}",
            )
        except Exception as exc:  # pragma: no cover - dialog path
            self._show_message(QMessageBox.Icon.Critical, "Compare Benchmark", str(exc))

    def _prompt_benchmark_path(self) -> Path | None:
        # Create dialog with custom handling to avoid stylesheet issues
        dialog = QFileDialog(self, "Save Compare Benchmark Results")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setNameFilter("CSV (*.csv)")
        dialog.setDefaultSuffix("csv")
        dialog.selectFile("compare_benchmark.csv")
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog, True)

        if dialog.exec() != QFileDialog.DialogCode.Accepted:
            return None
        return with_ending(self, dialog.selectedFiles()[0], ".csv")

    def _show_message(
        self,
        icon: QMessageBox.Icon,
        title: str,
        text: str,
        *,
        buttons: QMessageBox.StandardButtons = QMessageBox.StandardButton.Ok,
        default: QMessageBox.StandardButton | None = None,
    ) -> QMessageBox.StandardButton:
        box = QMessageBox(self)
        box.setIcon(icon)
        box.setWindowTitle(title)
        box.setText(text)
        box.setStandardButtons(buttons)
        if default is not None:
            box.setDefaultButton(default)
        return box.exec()

    def apply_theme(self, theme: str) -> None:
        # Widget-level styling is owned by the app-wide sheet (apply_app_theme);
        # here we only propagate the legacy theme key to the pane visualizers.
        self._apply_theme_to_panes(theme)

    def _error(self, message: str) -> None:
        QMessageBox.critical(self, "Compare Mode", message)


class CompareWindow(QMainWindow):
    def __init__(self, *, on_home: Callable[[], None] | None = None) -> None:
        super().__init__()
        self._on_home = on_home
        self._settings = QSettings(ORG_NAME, APP_NAME)
        self.setWindowTitle("Compare Algorithms")
        self.resize(1280, 860)
        self._view = CompareView()
        self.setCentralWidget(self._view)

        theme = self._settings.value("ui/theme", "dark")
        if isinstance(theme, bytes):
            theme = theme.decode()
        self.current_theme = theme if theme in {"dark", "high-contrast"} else "dark"

        # Initialize focus tracking (needs current_theme for the accent border)
        self._focused_pane = "left"  # Default to left pane
        self._setup_focus_management()

        self.apply_theme(self.current_theme)
        self._build_menu()

    def _build_menu(self) -> None:
        menu_bar = self.menuBar()
        if menu_bar is None:
            return
        view_menu = menu_bar.addMenu("&View")
        if view_menu is None:
            return
        if self._on_home is not None:
            home_action = QAction("Home", self)
            home_action.setStatusTip("Return to the launcher")
            home_action.triggered.connect(self._go_home)
            view_menu.addAction(home_action)
            view_menu.addSeparator()
        self.theme_action = QAction("High Contrast Mode", self)
        self.theme_action.setCheckable(True)
        self.theme_action.setChecked(self.current_theme == "high-contrast")
        self.theme_action.setStatusTip("Toggle a light, high-contrast theme for accessibility")
        self.theme_action.toggled.connect(self._on_theme_toggled)
        view_menu.addAction(self.theme_action)

    def _go_home(self) -> None:
        if self._on_home is not None:
            self._on_home()
        self.close()

    def apply_theme(self, theme: str) -> None:
        self.current_theme = theme if theme in {"dark", "high-contrast"} else "dark"
        self._settings.setValue("ui/theme", self.current_theme)
        app = QApplication.instance()
        if isinstance(app, QApplication):
            apply_app_theme(app, theme_for_settings(self.current_theme))
        self._view.apply_theme(self.current_theme)
        # Refresh the active-pane border so its tokenized accent tracks the new
        # theme immediately (not only on the next focus change).
        self._update_focus_indicator()

        if hasattr(self, "theme_action"):
            self.theme_action.blockSignals(True)
            self.theme_action.setChecked(self.current_theme == "high-contrast")
            self.theme_action.blockSignals(False)

    def _on_theme_toggled(self, checked: bool) -> None:
        theme = "high-contrast" if checked else "dark"
        self.apply_theme(theme)

    def _setup_focus_management(self) -> None:
        """Setup mouse click handlers for focus management."""
        if hasattr(self._view, "_left") and hasattr(self._view, "_right"):
            # Make visualizers focusable
            self._view._left.visualizer.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self._view._right.visualizer.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

            # Connect mouse press events to focus handlers
            self._view._left.visualizer.mousePressEvent = lambda e: self._on_pane_clicked("left", e)
            self._view._right.visualizer.mousePressEvent = lambda e: self._on_pane_clicked(
                "right", e
            )
            # Set initial focus indicator
            self._update_focus_indicator()

    def _on_pane_clicked(self, pane_side: str, event) -> None:
        """Handle pane click to change focus."""
        self._focused_pane = pane_side
        self._update_focus_indicator()

        # Clear focus from any text input fields
        if hasattr(self._view, "array_edit"):
            self._view.array_edit.clearFocus()

        # Set focus to the clicked visualizer
        if pane_side == "left":
            self._view._left.visualizer.setFocus(Qt.FocusReason.MouseFocusReason)
            super(type(self._view._left.visualizer), self._view._left.visualizer).mousePressEvent(
                event
            )
        else:
            self._view._right.visualizer.setFocus(Qt.FocusReason.MouseFocusReason)
            super(type(self._view._right.visualizer), self._view._right.visualizer).mousePressEvent(
                event
            )

    def _update_focus_indicator(self) -> None:
        """Update visual indicators for focused pane."""
        if not hasattr(self._view, "_left") or not hasattr(self._view, "_right"):
            return

        # Add visual border to focused pane (accent from the active theme token).
        # Selector-scoped to the visualizer class: a bare declaration would
        # propagate to descendant widgets and draw a second copy of the border
        # around the canvas (the "double rectangle" artifact).
        accent = theme_for_settings(self.current_theme).accent
        active = f"AlgorithmVisualizerBase {{ border: 2px solid {accent}; }}"
        inactive = "AlgorithmVisualizerBase { border: 1px solid transparent; }"
        if self._focused_pane == "left":
            self._view._left.visualizer.setStyleSheet(active)
            self._view._right.visualizer.setStyleSheet(inactive)
        else:
            self._view._left.visualizer.setStyleSheet(inactive)
            self._view._right.visualizer.setStyleSheet(active)

    def keyPressEvent(self, event) -> None:
        """Handle keyboard shortcuts for the focused pane."""
        if not hasattr(self._view, "_left") or not hasattr(self._view, "_right"):
            super().keyPressEvent(event)
            return

        # The keys do what the buttons do.
        if event.key() == Qt.Key.Key_Space:
            if self._view._controller.is_running():
                self._view._controller.toggle_pause()
            elif self._view._ensure_dataset():
                self._view._controller.play()

        elif event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Comma, Qt.Key.Key_Less):
            self._view._on_step_back()

        elif event.key() in (Qt.Key.Key_Right, Qt.Key.Key_Period, Qt.Key.Key_Greater):
            self._view._on_step_forward()

        elif event.key() == Qt.Key.Key_R:
            self._view._on_reset_clicked()

        elif event.key() == Qt.Key.Key_Tab:
            # Tab to switch focus between panes
            self._focused_pane = "right" if self._focused_pane == "left" else "left"
            self._update_focus_indicator()
            # Clear focus from text fields and set to visualizer
            if hasattr(self._view, "array_edit"):
                self._view.array_edit.clearFocus()
            focused_viz = (
                self._view._left.visualizer
                if self._focused_pane == "left"
                else self._view._right.visualizer
            )
            focused_viz.setFocus(Qt.FocusReason.TabFocusReason)
            event.accept()
            return

        else:
            # Pass unhandled events to parent
            super().keyPressEvent(event)
