"""録音管理モジュール."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np
import soundcard as sc
import soundfile as sf

if TYPE_CHECKING:
    from collections.abc import Callable


class RecordingState:
    """録音状態を管理するクラス."""

    def __init__(self, sample_rate: int = 16000) -> None:
        self.is_recording = False
        self.sample_rate = sample_rate
        self.recorded_data = {}

    def reset(self) -> None:
        """状態をリセット."""
        self.recorded_data = {}

    def set_data(self, key: str, data: np.ndarray) -> None:
        """データを設定."""
        self.recorded_data[key] = data

    def get_data(self, key: str) -> np.ndarray | None:
        """データを取得."""
        return self.recorded_data.get(key)

    def has_both(self) -> bool:
        """マイクとスピーカーの両方のデータがあるか."""
        return "mic" in self.recorded_data and "speaker" in self.recorded_data


class RecordingManager:
    """録音を管理するクラス."""

    def __init__(self, state: RecordingState) -> None:
        self.state = state
        self.error_callback = None

    def set_error_callback(self, callback: Callable) -> None:
        """エラーコールバックを設定."""
        self.error_callback = callback

    def record_microphone(self) -> None:
        """マイク入力を録音."""
        try:
            mic_device = sc.default_microphone()
            with mic_device.recorder(samplerate=self.state.sample_rate) as mic:
                data = []
                while self.state.is_recording:
                    chunk = mic.record(
                        numframes=self.state.sample_rate // 10
                    )  # 100ms chunks
                    if chunk is not None:
                        data.append(chunk)
                if data:
                    self.state.set_data("mic", np.concatenate(data))
        except Exception as e:
            if self.error_callback:
                self.error_callback("マイクエラー", str(e))

    def record_speaker_loopback(self) -> None:
        """スピーカーループバック音声を録音."""
        try:
            speaker_id = sc.default_speaker().name
            speaker_mic = sc.get_microphone(speaker_id, include_loopback=True)
            with speaker_mic.recorder(samplerate=self.state.sample_rate) as recorder:
                data = []
                while self.state.is_recording:
                    chunk = recorder.record(numframes=self.state.sample_rate // 10)
                    if chunk is not None:
                        data.append(chunk)
                if data:
                    self.state.set_data("speaker", np.concatenate(data))
        except Exception as e:
            if self.error_callback:
                self.error_callback("スピーカーエラー", str(e))

    def start_recording(self) -> None:
        """録音を開始."""
        self.state.is_recording = True
        self.state.reset()

        thread_mic = threading.Thread(target=self.record_microphone)
        thread_speaker = threading.Thread(target=self.record_speaker_loopback)

        thread_mic.daemon = True
        thread_speaker.daemon = True
        thread_mic.start()
        thread_speaker.start()

    def stop_recording(self) -> None:
        """録音を停止."""
        self.state.is_recording = False

    def save_combined_audio(self, output_path: str, mic_gain: float = 2.0) -> str:
        """音声を合成して保存.

        Args:
            output_path: 出力ファイルパス
            mic_gain: マイク入力のゲイン(倍率、デフォルト2.0)
        """
        """音声を合成して保存"""

        if not self.state.has_both():
            msg = "マイクまたはスピーカーの録音に失敗しました"
            raise ValueError(msg)

        mic_data = self.state.get_data("mic")
        speaker_data = self.state.get_data("speaker")

        # 音声データの形状を揃える
        if mic_data.ndim > 1:
            mic_data = mic_data[:, 0]
        if speaker_data.ndim > 1:
            speaker_data = speaker_data[:, 0]

        # 長さを揃える
        min_len = min(len(mic_data), len(speaker_data))
        mic_data = mic_data[:min_len]
        speaker_data = speaker_data[:min_len]

        # ミックス方法に応じて合成
        # マイク入力にゲインを適用
        mic_data = mic_data * mic_gain

        mic_max = np.max(np.abs(mic_data)) if np.max(np.abs(mic_data)) > 0 else 1
        speaker_max = (
            np.max(np.abs(speaker_data)) if np.max(np.abs(speaker_data)) > 0 else 1
        )

        mic_normalized = mic_data / mic_max
        speaker_normalized = speaker_data / speaker_max

        combined_data = mic_normalized + speaker_normalized
        max_val = np.max(np.abs(combined_data))
        if max_val > 0:
            combined_data = combined_data / max_val

        # ファイルを保存
        sf.write(
            file=output_path,
            data=combined_data,
            samplerate=self.state.sample_rate,
        )

        return str(Path(output_path).name)
