"""WhisperXを使った文字起こしモジュール"""

import threading
from pathlib import Path
import warnings

warnings.filterwarnings("ignore")


class TranscriptionManager:
    """文字起こしを管理するクラス"""

    def __init__(self):
        self.is_transcribing = False
        self.result_callback = None
        self.error_callback = None

    def set_result_callback(self, callback):
        """結果コールバックを設定"""
        self.result_callback = callback

    def set_error_callback(self, callback):
        """エラーコールバックを設定"""
        self.error_callback = callback

    def transcribe_audio(self, file_path: str) -> None:
        """音声ファイルを文字起こし（別スレッドで実行用）"""
        if self.is_transcribing:
            if self.error_callback:
                self.error_callback("文字起こしエラー", "既に文字起こし処理中です")
            return

        # ファイル存在確認
        if not Path(file_path).exists():
            if self.error_callback:
                self.error_callback("ファイルエラー", f"ファイルが見つかりません: {file_path}")
            return

        # 拡張子確認
        ext = Path(file_path).suffix.lower()
        if ext not in [".wav", ".mp3", ".flac", ".m4a", ".ogg"]:
            if self.error_callback:
                self.error_callback(
                    "ファイル形式エラー",
                    f"非対応の形式です: {ext}（対応形式: WAV, MP3, FLAC, M4A, OGG）",
                )
            return

        # バックグラウンド処理として開始
        thread = threading.Thread(target=self._transcribe_worker, args=(file_path,))
        thread.daemon = True
        thread.start()

    def _transcribe_worker(self, file_path: str) -> None:
        """実際の文字起こし処理（ワーカースレッド）"""
        try:
            self.is_transcribing = True

            if self.result_callback:
                self.result_callback("status", "🔄 WhisperXを初期化中...")

            # whisperXをインポート（遅延インポートで起動時間短縮）
            try:
                import whisperx
            except ImportError:
                if self.error_callback:
                    self.error_callback(
                        "インストールエラー",
                        "whisperXがインストールされていません。実行: pip install whisperx",
                    )
                return

            if self.result_callback:
                self.result_callback("status", "📂 音声ファイルをロード中...")

            # モデルをロード
            model = whisperx.load_model("base", device="cpu", language="ja")

            if self.result_callback:
                self.result_callback("status", "🎙️ 文字起こし処理中...")

            # 文字起こし実行
            result = model.transcribe(file_path)

            if self.result_callback:
                self.result_callback("status", "📝 結果を整形中...")

            # 結果を整形
            transcript = ""
            if result and "segments" in result:
                for segment in result["segments"]:
                    transcript += segment.get("text", "") + "\n"
            else:
                transcript = "文字起こし結果が取得できませんでした"

            if self.result_callback:
                self.result_callback("transcription", transcript)

        except Exception as e:
            if self.error_callback:
                self.error_callback("文字起こしエラー", str(e))
        finally:
            self.is_transcribing = False
