"""Textual UIモジュール"""

from pathlib import Path
from tkinter import filedialog
import tkinter as tk

from textual.app import ComposeResult, App
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, Input, Static, Label

from .recording import RecordingState, RecordingManager
from .transcription import TranscriptionManager


class RecordingApp(App):
    """システム音声録音TUIアプリケーション"""

    BINDINGS = [("q", "quit", "終了")]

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
        height: 1;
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

    def __init__(self):
        super().__init__()
        self.output_path = "combined_audio.wav"
        self.mic_gain = 2.0  # マイク入力のゲイン（倍率）

        # 録音管理の初期化
        self.recording_state = RecordingState(sample_rate=48000)
        self.recording_manager = RecordingManager(self.recording_state)
        self.recording_manager.set_error_callback(self._on_recording_error)

        # 文字起こし管理の初期化
        self.transcription_manager = TranscriptionManager()
        self.transcription_manager.set_result_callback(self._on_transcription_result)
        self.transcription_manager.set_error_callback(self._on_recording_error)

    def compose(self) -> ComposeResult:
        """UI レイアウトを作成"""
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
        """アプリ起動時"""
        self.query_one("#status_display", Static).update("準備完了")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """ボタン押下時のハンドラー"""
        if event.button.id == "browse_btn":
            self.action_browse_file()
        elif event.button.id == "start_btn":
            self.action_start_recording()
        elif event.button.id == "stop_btn":
            self.action_stop_recording()
        elif event.button.id == "transcribe_btn":
            self.action_transcribe_audio()

    def action_browse_file(self) -> None:
        """ファイル参照ダイアログを開く"""
        root = tk.Tk()
        root.withdraw()  # ウィンドウを非表示

        # 初期ディレクトリを取得（ホームディレクトリまたはカレントディレクトリ）
        initial_dir = str(Path.home() / "Downloads")
        if not Path(initial_dir).exists():
            initial_dir = "."

        file_path = filedialog.asksaveasfilename(
            title="保存先を選択してください",
            defaultextension=".wav",
            filetypes=[
                ("WAV files", "*.wav"),
                ("MP3 files", "*.mp3"),
                ("FLAC files", "*.flac"),
                ("All files", "*.*"),
            ],
            initialfile="combined_audio.wav",
            initialdir=initial_dir,
        )
        root.destroy()

        if file_path:
            self.output_path = file_path
            self.query_one("#file_path", Input).value = self.output_path
            self.query_one("#status_display", Static).update(
                f"✅ ファイル選択: {Path(file_path).name}"
            )
        else:
            self.query_one("#status_display", Static).update(
                "ファイル選択: キャンセルされました"
            )

    def action_start_recording(self) -> None:
        """録音を開始"""
        if self.recording_state.is_recording:
            self.query_one("#status_display", Static).update("既に録音中です")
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
        """録音を停止"""
        self.recording_manager.stop_recording()
        self.query_one("#stop_btn", Button).disabled = True
        self.query_one("#status_display", Static).update("⏸️ 処理中...")

        # 短時間の遅延後に処理を進める
        self.set_timer(0.5, self._finalize_recording)

    def _finalize_recording(self) -> None:
        """録音を終了して保存"""
        try:
            filename = self.recording_manager.save_combined_audio(
                self.output_path, mic_gain=self.mic_gain
            )
            self.query_one("#status_display", Static).update("✅ 録音完了・保存完了")
            self.query_one("#output_display", Static).update(
                f"✅ 保存完了: {filename}\n"
                f"📍 パス: {self.output_path}"
            )
        except Exception as e:
            self._on_recording_error("保存エラー", str(e))
        finally:
            # UI更新
            self.query_one("#start_btn", Button).disabled = False
            self.query_one("#browse_btn", Button).disabled = False

    def _on_recording_error(self, error_type: str, message: str) -> None:
        """エラーハンドラー"""
        self.query_one("#status_display", Static).update(f"❌ {error_type}: {message}")

    def action_transcribe_audio(self) -> None:
        """音声ファイルを文字起こし"""
        file_path = self.output_path

        # UI更新
        self.query_one("#transcribe_btn", Button).disabled = True
        self.query_one("#status_display", Static).update("🔄 文字起こし処理中...")

        # 文字起こし開始（バックグラウンド処理）
        self.transcription_manager.transcribe_audio(file_path)

    def _on_transcription_result(self, result_type: str, content: str) -> None:
        """文字起こし結果のコールバック"""
        if result_type == "status":
            # ステータス更新
            self.query_one("#status_display", Static).update(content)
        elif result_type == "transcription":
            # 文字起こし完了
            output_display = self.query_one("#output_display", Static)
            output_display.update(
                f"✅ 文字起こし完了\n\n【文字起こし結果】\n{content}"
            )
            self.query_one("#status_display", Static).update("✅ 文字起こし完了")
            self.query_one("#transcribe_btn", Button).disabled = False
