"""WhisperXを使った文字起こしモジュール."""

import shutil
import subprocess
import tempfile
import threading
import time
import warnings
from collections.abc import Callable
from pathlib import Path

import soundfile as sf
import torch
import whisperx
from faster_whisper.utils import _MODELS
from huggingface_hub import snapshot_download
from tqdm import tqdm

warnings.filterwarnings("ignore")


class _DownloadProgressTqdm(tqdm):
    """snapshot_download の進捗をコールバックへ流す tqdm."""

    _progress_callback = None

    @classmethod
    def set_progress_callback(cls, progress_callback: Callable) -> None:
        cls._progress_callback = progress_callback

    def __init__(self, *args, **kwargs) -> None:  # noqa: ANN002, ANN003
        super().__init__(*args, **kwargs)
        self._emit_progress()

    def update(self, n: int = 1) -> None:
        super().update(n)
        self._emit_progress()

    def close(self) -> None:
        self._emit_progress()
        super().close()

    def _emit_progress(self) -> None:
        progress_callback = self.__class__._progress_callback  # noqa: SLF001
        if progress_callback is None:
            return

        total = self.total or 0
        percent = 0.0 if total <= 0 else min(self.n / total, 1.0) * 100

        message = f"モデルを準備中(ない場合はダウンロードします)... ({self.n}/{total})"
        progress_callback(percent, message)


class TranscriptionManager:
    """文字起こしを管理するクラス."""

    def __init__(self) -> None:
        self.is_transcribing = False
        self.result_callback = None
        self.error_callback = None

    def set_result_callback(self, callback: Callable) -> None:
        """結果コールバックを設定."""
        self.result_callback = callback

    def set_error_callback(self, callback: Callable) -> None:
        """エラーコールバックを設定."""
        self.error_callback = callback

    def _notify_progress(self, percent: int, message: str) -> None:
        """進捗通知を送る."""
        if self.result_callback:
            self.result_callback("progress", {"percent": percent, "message": message})

    def _ensure_ffmpeg_available(self) -> None:
        """Ffmpeg 実行ファイルの存在を確認する."""
        if shutil.which("ffmpeg"):
            return

        msg = "ffmpeg が見つかりません。Windows の PATH に ffmpeg を追加してください。"
        raise FileNotFoundError(msg)

    def _download_model(self, model_name: str, model_dir: Path) -> None:
        """WhisperX が使う変換済みモデルをダウンロードする."""
        repo_id = _MODELS.get(model_name)
        if repo_id is None:
            msg = f"未対応のモデルです: {model_name}"
            raise ValueError(msg)

        if self.result_callback:
            self.result_callback(
                "status", f"📥 モデルをダウンロード中... ({model_name})"
            )
        self._notify_progress(20, f"モデルをダウンロード中... ({model_name})")

        _DownloadProgressTqdm.set_progress_callback(
            lambda percent, message: self._notify_progress(
                20 + int(percent * 0.1), message
            )
        )

        try:
            snapshot_download(
                repo_id,
                cache_dir=model_dir,
                allow_patterns=[
                    "config.json",
                    "preprocessor_config.json",
                    "model.bin",
                    "tokenizer.json",
                    "vocabulary.*",
                ],
                local_files_only=False,
                tqdm_class=_DownloadProgressTqdm,
                local_dir_use_symlinks=False,
            )
        finally:
            _DownloadProgressTqdm.set_progress_callback(None)

    def transcribe_audio(self, file_path: str) -> None:
        """音声ファイルを文字起こし(別スレッドで実行用)."""
        if self.is_transcribing:
            if self.error_callback:
                self.error_callback("文字起こしエラー", "既に文字起こし処理中です")
            return

        # ファイル存在確認
        if not Path(file_path).exists():
            if self.error_callback:
                self.error_callback(
                    "ファイルエラー", f"ファイルが見つかりません: {file_path}"
                )
            return

        # 拡張子確認
        ext = Path(file_path).suffix.lower()
        if ext not in [".wav", ".mp3", ".flac", ".m4a", ".ogg"]:
            if self.error_callback:
                self.error_callback(
                    "ファイル形式エラー",
                    f"非対応の形式です: {ext}(対応形式: WAV, MP3, FLAC, M4A, OGG)",
                )
            return

        # バックグラウンド処理として開始
        thread = threading.Thread(target=self._transcribe_worker, args=(file_path,))
        thread.daemon = True
        thread.start()

    def _transcribe_worker(self, file_path: str) -> None:
        """実際の文字起こし処理(ワーカースレッド)."""
        try:
            self.is_transcribing = True
            started_at = time.monotonic()

            if self.result_callback:
                self.result_callback("status", "🔄 WhisperXを初期化中(1/5)...")
            self._notify_progress(5, "WhisperXを初期化中")

            if self.result_callback:
                self.result_callback("status", "📂 aiモデルをロード中(2/5)...")
            self._notify_progress(15, "aiモデルをロード中")

            # モデルをロード
            model_name = "large-v3-turbo"
            model_dir = Path("./models")
            model_dir.mkdir(exist_ok=True)
            self._download_model(model_name, model_dir)

            # 環境に応じて推論デバイスを自動選択する。
            device = "cuda" if torch.cuda.is_available() else "cpu"
            compute_type = "float16" if device == "cuda" else "int8"
            self._notify_progress(
                25, f"モデルをロード中 (device={device}, compute_type={compute_type})"
            )

            try:
                model = whisperx.load_model(
                    model_name,
                    device=device,
                    compute_type=compute_type,
                    download_root=model_dir,
                    local_files_only=False,
                )
            except Exception:
                if device != "cpu":
                    self._notify_progress(
                        25, "GPU初期化に失敗したためCPUへ切り替えます"
                    )
                    model = whisperx.load_model(
                        model_name,
                        device="cpu",
                        compute_type="int8",
                        download_root=model_dir,
                        local_files_only=False,
                    )
                else:
                    raise
            self._notify_progress(30, "モデルの準備が完了")

            if self.result_callback:
                self.result_callback("status", "🎙️ 文字起こし処理中(3/5)...")
            self._notify_progress(35, "音声ファイルを変換中")

            # WhisperX の音声読み込みは ffmpeg に依存するため事前に確認する。
            self._ensure_ffmpeg_available()

            def progress_callback(percent: float) -> None:
                self._notify_progress(int(percent), "文字起こしを実行中")

            if self.result_callback:
                self.result_callback("status", "🎙️ 文字起こし処理中(4/5...")
            self._notify_progress(1, "文字起こし中")

            # 文字起こし実行
            result = model.transcribe(file_path, progress_callback=progress_callback)
            self._notify_progress(80, "文字起こし結果を受信")

            if self.result_callback:
                self.result_callback("status", "📝 結果を整形中(5/5)...")
            self._notify_progress(85, "結果を整形中")

            # 結果を整形
            transcript = ""
            if result and "segments" in result:
                segments = result["segments"]
                total_segments = len(segments)
                for index, segment in enumerate(segments, start=1):
                    transcript += segment.get("text", "") + "\n"
                    if total_segments > 0:
                        percent = 85 + int((index / total_segments) * 14)
                        self._notify_progress(min(percent, 99), "結果を整形中")
            else:
                transcript = "文字起こし結果が取得できませんでした"

            elapsed = time.monotonic() - started_at
            self._notify_progress(100, f"完了 ({elapsed:.1f}秒)")

            if self.result_callback:
                self.result_callback("transcription", transcript)

        except FileNotFoundError as e:
            if self.error_callback:
                self.error_callback(
                    "文字起こしエラー",
                    f"{e}\n対処: ffmpeg をインストールし、PATH を通してから再実行してください。",
                )
        except Exception as e:
            if self.error_callback:
                self.error_callback("文字起こしエラー", str(e))
        finally:
            self.is_transcribing = False

    def _ensure_sample_rate(self, file_path: str, target_sr: int = 16000) -> str:
        """入力ファイルのサンプルレート/チャンネルを確認し、必要なら変換して変換済みファイルのパスを返す.

        - 変換には `ffmpeg` を利用します。`ffmpeg` が存在しない場合は元ファイルを返します.
        - 変換後ファイルは一時ディレクトリに保存し、元ファイルより新しければ再利用します.
        """
        src = Path(file_path)
        try:
            info = sf.info(src)
            sr = info.samplerate
            channels = info.channels
        except Exception:
            return file_path

        if sr == target_sr and channels == 1:
            return file_path

        out_name = f"{src.stem}_{target_sr}hz_mono.wav"
        out_path = Path(tempfile.gettempdir()) / out_name

        try:
            src_mtime = src.stat().st_mtime
            if out_path.exists() and out_path.stat().st_mtime >= src_mtime:
                return str(out_path)
        except Exception:
            pass

        cmd = [
            "ffmpeg",
            "-nostdin",
            "-y",
            "-i",
            str(src),
            "-ar",
            str(target_sr),
            "-ac",
            "1",
            str(out_path),
        ]

        try:
            subprocess.run(
                cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
            )
            return str(out_path)
        except FileNotFoundError:
            if self.result_callback:
                self.result_callback(
                    "status", "⚠️ ffmpeg が見つかりません。変換をスキップします。"
                )
            return file_path
        except Exception as e:
            if self.result_callback:
                self.result_callback(
                    "status", f"⚠️ 変換に失敗しました: {e}(変換をスキップ)"
                )
            return file_path
