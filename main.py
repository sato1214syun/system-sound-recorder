"""システム音声録音器 - エントリーポイント."""

from src.ui import RecordingApp


def main() -> None:
    """メインアプリケーション."""
    app = RecordingApp()
    app.run()


if __name__ == "__main__":
    main()
