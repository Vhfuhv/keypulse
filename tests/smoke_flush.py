from pathlib import Path
import tempfile

from PySide6.QtWidgets import QApplication

from app.input.keyboard_listener import KeyEventAggregator
from app.main import KeyPulseController
from app.settings.config import ConfigManager


def main() -> None:
    app = QApplication.instance() or QApplication([])
    controller = KeyPulseController(app)
    temp_dir = Path(tempfile.mkdtemp())
    controller.config = ConfigManager(temp_dir / "settings.json")
    controller.database.close()
    from app.storage.database import Database
    from app.storage.repository import StatsRepository
    from app.stats.service import StatsService

    controller.database = Database(controller.config.database_path)
    controller.repo = StatsRepository(controller.database.conn)
    controller.stats = StatsService(controller.repo)
    controller.window.stats = controller.stats
    controller.window.repo = controller.repo
    controller.aggregator = KeyEventAggregator()
    controller.aggregator.handle_press("a")
    controller.flush()
    total = controller.stats.summary("all")["total"]
    print("flush total", total)
    controller.listener.stop()
    controller.tray.hide()
    controller.database.close()


if __name__ == "__main__":
    main()
