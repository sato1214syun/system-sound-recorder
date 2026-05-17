"""Textual UIモジュール."""

import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Input, Label, Static

from .recording import RecordingManager, RecordingState
from .transcription import TranscriptionManager


class RecordingApp(App):
    """システム音声録音TUIアプリケーション."""

    BINDINGS = (("q", "quit", "終了"),)

    CSS = """
    Screen {
        layout: vertical;
        background: $surface;
    }

    #title {
        dock: top;
        height: 1;
        content-align: center middle;
        background: $boost;
        color: $text;
    }

    .input-row {
        height: 3;
        margin-bottom: 1;
    }

    .label {
        width: 12;
        content-align: left middle;
    }

    #file_path {
        width: 1fr;
    }

    #browse_btn {
        width: 8;
        margin-left: 1;
    }

    .button-row {
        height: 3;
        margin-bottom: 1;
    }

    #start_btn {
        width: 15;
    }

    #stop_btn {
        width: 15;
        margin-left: 1;
    }

    #transcribe_btn {
        width: 20;
        margin-left: 1;
    }

    .status {
        height: auto;
        margin-bottom: 1;
        border: solid cyan;
        content-align: left middle;
    }

    .output {
        height: auto;
        border: solid cyan;
        padding: 1;
    }
    """

    def __init__(self) -> None:
        super().__init__()
        self.output_path = "combined_audio.wav"
        self.mic_gain = 2.0  # マイク入力のゲイン(倍率)
        self.transcription_progress = 0
        self.transcription_stage = "待機中"
        self.transcription_started_at = None
        self._transcription_status_timer = None
        self._progress_frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        self._progress_frame_index = 0

        # 録音管理の初期化 (録音は16kHzで行う).
        self.recording_state = RecordingState(sample_rate=16000)
        self.recording_manager = RecordingManager(self.recording_state)
        self.recording_manager.set_error_callback(self._on_recording_error)

        # 文字起こし管理の初期化
        self.transcription_manager = TranscriptionManager()
        self.transcription_manager.set_result_callback(
            self._on_transcription_result_threadsafe
        )
        self.transcription_manager.set_error_callback(
            self._on_transcription_error_threadsafe
        )

    def compose(self) -> ComposeResult:
        """UI レイアウトを作成."""
        yield Vertical(
            Label("🎙️ システム音声録音器", id="title"),
            Horizontal(
                Static("ファイルパス:", classes="label"),
                Input(
                    value=self.output_path,
                    id="file_path",
                    classes="input-field",
                ),
                Button("参照", id="browse_btn", variant="primary"),
                classes="input-row",
            ),
            Horizontal(
                Button("▶ 録音開始", id="start_btn", variant="success"),
                Button(
                    "⏹ 録音停止",
                    id="stop_btn",
                    variant="error",
                    disabled=True,
                ),
                Button(
                    "📝 文字起こし",
                    id="transcribe_btn",
                    variant="warning",
                ),
                classes="button-row",
            ),
            Static("準備完了", id="status_display", classes="status"),
            Static("", id="output_display", classes="output"),
            id="main_container",
        )

    def on_mount(self) -> None:
        """アプリ起動時."""
        self.query_one("#status_display", Static).update("準備完了")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """ボタン押下時のハンドラー."""
        if event.button.id == "browse_btn":
            self.action_browse_file()
        elif event.button.id == "start_btn":
            self.action_start_recording()
        elif event.button.id == "stop_btn":
            self.action_stop_recording()
        elif event.button.id == "transcribe_btn":
            self.action_transcribe_audio()

    def action_browse_file(self) -> None:
        """ファイル参照ダイアログを開く."""
        root = tk.Tk()
        root.withdraw()  # ウィンドウを非表示

        # 初期ディレクトリを取得(ホームディレクトリまたはカレントディレクトリ).
        initial_dir = str(Path.home() / "Downloads")
        if not Path(initial_dir).exists():
            initial_dir = "."

        # 参照時に空ファイルが生成されないよう、フォルダのみ選択する。
        selected_dir = filedialog.askdirectory(
            title="保存先フォルダを選択してください",
            initialdir=initial_dir,
            mustexist=True,
        )
        root.destroy()

        if selected_dir:
            current_name = Path(self.query_one("#file_path", Input).value).name
            if not current_name:
                current_name = "combined_audio.wav"

            self.output_path = str(Path(selected_dir) / current_name)
            self.query_one("#file_path", Input).value = self.output_path
            self.query_one("#status_display", Static).update(
                f"✅ 保存先を選択: {Path(self.output_path).parent}"
            )
        else:
            self.query_one("#status_display", Static).update(
                "ファイル選択: キャンセルされました"
            )

    def action_start_recording(self) -> None:
        """録音を開始."""
        if self.recording_state.is_recording:
            self.query_one("#status_display", Static).update("既に録音中です")
            return

        current_output = self.query_one("#file_path", Input).value.strip()
        if current_output:
            self.output_path = current_output

        if not self._confirm_overwrite_if_exists(self.output_path, "録音"):
            self.query_one("#status_display", Static).update(
                "録音開始: キャンセルされました"
            )
            return

        # UI更新
        self.query_one("#start_btn", Button).disabled = True
        self.query_one("#stop_btn", Button).disabled = False
        self.query_one("#browse_btn", Button).disabled = True
        self.query_one("#status_display", Static).update("🔴 録音中...")

        # 録音開始
        self.recording_manager.start_recording()
        self.query_one("#output_display", Static).update(
            "🎤 マイク: 録音中...\n📊 スピーカー: 録音中..."
        )

    def action_stop_recording(self) -> None:
        """録音を停止."""
        self.recording_manager.stop_recording()
        self.query_one("#stop_btn", Button).disabled = True
        self.query_one("#status_display", Static).update("⏸️ 処理中...")

        # 短時間の遅延後に処理を進める
        self.set_timer(0.5, self._finalize_recording)

    def _finalize_recording(self) -> None:
        """録音を終了して保存."""
        try:
            filename = self.recording_manager.save_combined_audio(
                self.output_path, mic_gain=self.mic_gain
            )
            self.query_one("#status_display", Static).update("✅ 録音完了・保存完了")
            self.query_one("#output_display", Static).update(
                f"✅ 保存完了: {filename}\n📍 パス: {self.output_path}"
            )
        except Exception as e:
            self._on_recording_error("保存エラー", str(e))
        finally:
            # UI更新
            self.query_one("#start_btn", Button).disabled = False
            self.query_one("#browse_btn", Button).disabled = False

    def _on_recording_error(self, error_type: str, message: str) -> None:
        """エラーハンドラー."""
        self.query_one("#status_display", Static).update(f"❌ {error_type}: {message}")

    def _on_transcription_error(self, error_type: str, message: str) -> None:
        """文字起こしエラーハンドラー."""
        if self._transcription_status_timer:
            self._transcription_status_timer.stop()
            self._transcription_status_timer = None

        self.transcription_started_at = None
        self.transcription_progress = 0
        self.transcription_stage = "エラー"

        self.query_one("#status_display", Static).update(f"❌ {error_type}: {message}")
        self.query_one("#transcribe_btn", Button).disabled = False

    def _update_transcription_status_tick(self) -> None:
        """文字起こし中の経過ステータスを更新."""
        if not self.transcription_manager.is_transcribing:
            return

        elapsed_sec = 0.0
        if self.transcription_started_at is not None:
            elapsed_sec = time.monotonic() - self.transcription_started_at

        frame = self._progress_frames[self._progress_frame_index]
        self._progress_frame_index = (self._progress_frame_index + 1) % len(
            self._progress_frames
        )

        self.query_one("#status_display", Static).update(
            f"{frame} 文字起こし中: {self.transcription_stage} ({self.transcription_progress}%) "
            f"経過 {elapsed_sec:.1f}秒"
        )

    def _render_transcription_status(self) -> None:
        """現在の進捗状態をステータス欄へ反映する."""
        elapsed_sec = 0.0
        if self.transcription_started_at is not None:
            elapsed_sec = time.monotonic() - self.transcription_started_at

        frame = self._progress_frames[self._progress_frame_index]
        self.query_one("#status_display", Static).update(
            f"{frame} 文字起こし中: {self.transcription_stage} ({self.transcription_progress}%) "
            f"経過 {elapsed_sec:.1f}秒"
        )

    def _confirm_overwrite_if_exists(self, target_path: str, action_name: str) -> bool:
        """既存ファイルがある場合に上書き確認を行う."""
        if not target_path:
            return True

        path = Path(target_path)
        if not path.exists():
            return True

        root = tk.Tk()
        root.withdraw()
        try:
            return messagebox.askyesno(
                "上書き確認",
                (
                    f"同名ファイルが既に存在します:\n{path}\n\n"
                    f"{action_name}を続行すると上書きされる可能性があります。\n"
                    "続行しますか?"
                ),
            )
        finally:
            root.destroy()

    def _get_transcription_output_path(self) -> Path:
        """文字起こし結果の保存先パスを作成する."""
        return Path(self.output_path).with_suffix(".txt")

    def _save_transcription_result(self, content: str) -> Path:
        """文字起こし結果をテキストファイルに保存する."""
        output_path = self._get_transcription_output_path()
        output_path.write_text(content, encoding="utf-8")
        return output_path

    def action_transcribe_audio(self) -> None:
        """音声ファイルを文字起こし."""
        current_output = self.query_one("#file_path", Input).value.strip()
        if current_output:
            self.output_path = current_output

        transcription_output_path = self._get_transcription_output_path()
        if not self._confirm_overwrite_if_exists(
            str(transcription_output_path), "文字起こし"
        ):
            self.query_one("#status_display", Static).update(
                "文字起こし開始: キャンセルされました"
            )
            return

        file_path = self.output_path

        # UI更新
        self.query_one("#transcribe_btn", Button).disabled = True
        self.transcription_progress = 0
        self.transcription_stage = "開始準備中"
        self.transcription_started_at = time.monotonic()
        self._progress_frame_index = 0
        self.query_one("#status_display", Static).update(
            "🔄 文字起こし処理を開始します..."
        )

        if self._transcription_status_timer:
            self._transcription_status_timer.stop()
        self._transcription_status_timer = self.set_interval(
            0.2, self._update_transcription_status_tick
        )

        # 文字起こし開始(バックグラウンド処理).
        self.transcription_manager.transcribe_audio(file_path)

    def _on_transcription_result(self, result_type: str, content: str) -> None:
        """文字起こし結果のコールバック."""
        if result_type == "status":
            # ステータス更新
            self.transcription_stage = str(content).replace("...", "")
            self._render_transcription_status()
        elif result_type == "progress":
            if isinstance(content, dict):
                self.transcription_progress = int(content.get("percent", 0))
                self.transcription_stage = str(
                    content.get("message", self.transcription_stage)
                )
                self._render_transcription_status()
        elif result_type == "transcription":
            # 文字起こし完了
            if self._transcription_status_timer:
                self._transcription_status_timer.stop()
                self._transcription_status_timer = None

            self.transcription_progress = 100
            saved_path = self._save_transcription_result(content)
            elapsed_text = ""
            if self.transcription_started_at is not None:
                elapsed = time.monotonic() - self.transcription_started_at
                elapsed_text = f" ({elapsed:.1f}秒)"

            self.query_one("#status_display", Static).update(
                f"✅ 文字起こし完了(100%){elapsed_text}\n📄 保存先: {saved_path}"
            )
            self.query_one("#output_display", Static).update(
                f"【文字起こし結果】\n{content}"
            )
            self.transcription_started_at = None
            self.query_one("#transcribe_btn", Button).disabled = False

    def _on_transcription_result_threadsafe(
        self, result_type: str, content: str
    ) -> None:
        """ワーカースレッドからの結果通知をメインスレッドへ転送する."""
        self.call_from_thread(self._on_transcription_result, result_type, content)

    def _on_transcription_error_threadsafe(self, error_type: str, message: str) -> None:
        """ワーカースレッドからのエラー通知をメインスレッドへ転送する."""
        self.call_from_thread(self._on_transcription_error, error_type, message)
