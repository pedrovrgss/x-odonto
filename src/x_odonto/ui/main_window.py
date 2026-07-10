from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QDate, QPoint, QRect, Qt, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from x_odonto.core.config import AppConfig, change_data_dir
from x_odonto.integrations.odonto_rx import RxHeader, load_source_image, process_rx_image
from x_odonto.storage.image_storage import (
    EXAM_TYPES,
    ImageClassification,
    build_destination_dir,
    build_destination_filename,
    exam_type_label,
    next_available_path,
    store_patient_image,
)
from x_odonto.storage.import_organizer import (
    ImportSuggestion,
    scan_import_files,
    suggest_import,
    update_suggestion,
)
from x_odonto.storage.models import ImageRecord, Patient
from x_odonto.storage.repositories import (
    DuplicatePatientError,
    create_patient,
    delete_image,
    find_patient_by_slug,
    list_images_for_patient,
    list_patients,
    update_image,
)

DISPLAY_DATE_FORMAT = "dd/MM/yyyy"
STORAGE_DATE_FORMAT = "yyyy-MM-dd"


class MainWindow(QMainWindow):
    def __init__(self, config: AppConfig) -> None:
        super().__init__()
        self.config = config
        self.current_patient: Patient | None = None
        self.current_images: list[ImageRecord] = []
        self.displayed_images: list[ImageRecord] = []

        self.setWindowTitle("X-Odonto")
        self.resize(1180, 720)
        self._build_menu_bar()
        self.setCentralWidget(self._build_content())
        self._apply_style()
        self.refresh_patients()

    def _build_menu_bar(self) -> None:
        file_menu = self.menuBar().addMenu("Arquivo")
        organize_action = QAction("Organizar pasta existente...", self)
        organize_action.triggered.connect(self.open_import_organizer_dialog)
        file_menu.addAction(organize_action)

        settings_menu = self.menuBar().addMenu("Configuracoes")
        preferences_action = QAction("Preferencias...", self)
        preferences_action.triggered.connect(self.open_settings_dialog)
        settings_menu.addAction(preferences_action)

    def _build_content(self) -> QWidget:
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        title = QLabel("X-Odonto")
        title.setObjectName("AppTitle")
        layout.addWidget(title)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(self._build_patients_panel())
        splitter.addWidget(self._build_patient_detail_panel())
        splitter.setSizes([340, 840])
        layout.addWidget(splitter, 1)
        return root

    def _build_patients_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 12, 0)
        layout.setSpacing(8)

        header = QLabel("Pacientes")
        header.setObjectName("SectionTitle")
        layout.addWidget(header)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Buscar paciente")
        self.search_input.textChanged.connect(self.refresh_patients)
        layout.addWidget(self.search_input)

        self.new_patient_button = QPushButton("Novo paciente")
        self.new_patient_button.clicked.connect(self.create_patient_from_dialog)
        layout.addWidget(self.new_patient_button)

        self.patient_list = QListWidget()
        self.patient_list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.patient_list.currentItemChanged.connect(self.on_patient_selected)
        layout.addWidget(self.patient_list, 1)

        return panel

    def _build_patient_detail_panel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 0, 0, 0)
        layout.setSpacing(10)

        self.patient_name_label = QLabel("Selecione um paciente")
        self.patient_name_label.setObjectName("SectionTitle")
        layout.addWidget(self.patient_name_label)

        actions = QHBoxLayout()
        self.add_image_button = QPushButton("Adicionar imagem")
        self.add_image_button.clicked.connect(self.add_image_for_current_patient)
        self.add_image_button.setEnabled(False)
        actions.addWidget(self.add_image_button)
        self.prepare_rx_button = QPushButton("Preparar RX")
        self.prepare_rx_button.clicked.connect(self.prepare_rx_for_selected_image)
        self.prepare_rx_button.setEnabled(False)
        actions.addWidget(self.prepare_rx_button)
        self.delete_image_button = QPushButton("Excluir")
        self.delete_image_button.clicked.connect(self.delete_selected_image)
        self.delete_image_button.setEnabled(False)
        actions.addWidget(self.delete_image_button)
        actions.addStretch(1)
        layout.addLayout(actions)

        content = QSplitter(Qt.Orientation.Horizontal)
        content.addWidget(self._build_images_table())
        content.addWidget(self._build_preview_panel())
        content.setSizes([540, 300])
        layout.addWidget(content, 1)
        return panel

    def _build_images_table(self) -> QWidget:
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        filters = QHBoxLayout()
        self.category_filter = QComboBox()
        self.category_filter.addItem("Todos os tipos", "")
        self.category_filter.currentIndexChanged.connect(self.apply_image_filters)
        filters.addWidget(self.category_filter)
        filters.addStretch(1)
        layout.addLayout(filters)

        self.images_table = QTableWidget(0, 4)
        self.images_table.setHorizontalHeaderLabels(
            ["Data", "Tipo", "Local", "Arquivo"]
        )
        self.images_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.images_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.images_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.images_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.images_table.verticalHeader().setVisible(False)
        self.images_table.itemSelectionChanged.connect(self.update_preview)
        self.images_table.itemDoubleClicked.connect(
            lambda _item: self.show_selected_image_fullscreen()
        )
        layout.addWidget(self.images_table)
        return wrapper

    def _build_preview_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("PreviewPanel")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        self.preview_title = QLabel("Preview")
        self.preview_title.setObjectName("PreviewTitle")
        header.addWidget(self.preview_title)
        header.addStretch(1)
        self.fullscreen_button = QToolButton()
        self.fullscreen_button.setText("Tela cheia")
        self.fullscreen_button.clicked.connect(self.show_selected_image_fullscreen)
        self.fullscreen_button.setEnabled(False)
        header.addWidget(self.fullscreen_button)
        layout.addLayout(header)

        self.preview_label = QLabel("Nenhuma imagem selecionada")
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumSize(260, 320)
        self.preview_label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.preview_label.setWordWrap(True)
        layout.addWidget(self.preview_label, 1)
        return panel

    def refresh_patients(self) -> None:
        selected_id = self.current_patient.id if self.current_patient else None
        self.patient_list.clear()
        patients = list_patients(self.config.database_path, self.search_input.text())
        for patient in patients:
            item = QListWidgetItem(patient.name)
            item.setData(Qt.ItemDataRole.UserRole, patient)
            self.patient_list.addItem(item)
            if selected_id == patient.id:
                self.patient_list.setCurrentItem(item)

        if not patients:
            self.current_patient = None
            self.refresh_patient_detail()

    def open_settings_dialog(self) -> None:
        dialog = SettingsDialog(self.config, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.selected_data_dir is None:
            return

        self.apply_data_dir_change(dialog.selected_data_dir)

    def open_import_organizer_dialog(self) -> None:
        dialog = ImportOrganizerDialog(self.config, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.refresh_patients()

    def open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config.data_dir)))

    def apply_data_dir_change(self, selected_path: Path) -> None:
        response = ask_yes_no(
            self,
            "Trocar pasta de dados",
            (
                "O X-Odonto vai usar esta pasta como armazenamento.\n\n"
                "Arquivos da pasta atual nao serao movidos automaticamente."
            ),
        )
        if not response:
            return

        try:
            self.config = change_data_dir(selected_path)
        except Exception as exc:
            QMessageBox.critical(self, "Falha ao trocar pasta", str(exc))
            return

        self.current_patient = None
        self.current_images = []
        self.displayed_images = []
        self.search_input.clear()
        self.refresh_patients()

    def create_patient_from_dialog(self) -> None:
        name, accepted = QInputDialog.getText(self, "Novo paciente", "Nome do paciente:")
        if not accepted:
            return

        try:
            patient = create_patient(self.config.database_path, name)
        except DuplicatePatientError:
            QMessageBox.warning(self, "Paciente duplicado", "Ja existe um paciente com esse nome.")
            return
        except ValueError as exc:
            QMessageBox.warning(self, "Nome invalido", str(exc))
            return

        (self.config.patients_dir / patient.slug).mkdir(parents=True, exist_ok=True)
        self.current_patient = patient
        self.search_input.clear()
        self.refresh_patients()
        self.select_patient(patient.id)

    def select_patient(self, patient_id: int) -> None:
        for index in range(self.patient_list.count()):
            item = self.patient_list.item(index)
            patient = item.data(Qt.ItemDataRole.UserRole)
            if patient.id == patient_id:
                self.patient_list.setCurrentItem(item)
                return

    def on_patient_selected(
        self,
        current: QListWidgetItem | None,
        _previous: QListWidgetItem | None,
    ) -> None:
        self.current_patient = current.data(Qt.ItemDataRole.UserRole) if current else None
        self.refresh_patient_detail()

    def refresh_patient_detail(self) -> None:
        patient = self.current_patient
        self.add_image_button.setEnabled(patient is not None)
        self.prepare_rx_button.setEnabled(False)
        self.fullscreen_button.setEnabled(False)
        self.delete_image_button.setEnabled(False)
        self.patient_name_label.setText(patient.name if patient else "Selecione um paciente")

        self.current_images = (
            list_images_for_patient(self.config.database_path, patient.id) if patient else []
        )
        self.refresh_filter_options()
        self.apply_image_filters()

    def refresh_filter_options(self) -> None:
        self._replace_filter_options(
            self.category_filter,
            "Todos os tipos",
            sorted({image.category for image in self.current_images}),
        )

    def _replace_filter_options(
        self,
        combo: QComboBox,
        empty_label: str,
        values: list[str],
    ) -> None:
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(empty_label, "")
        for value in values:
            combo.addItem(exam_type_label(value), value)
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def apply_image_filters(self) -> None:
        category = self.category_filter.currentData() if hasattr(self, "category_filter") else ""

        self.displayed_images = []
        for image in self.current_images:
            if category and image.category != category:
                continue
            self.displayed_images.append(image)

        self.populate_images_table()

    def populate_images_table(self) -> None:
        self.images_table.setRowCount(len(self.displayed_images))
        for row_index, image in enumerate(self.displayed_images):
            values = [
                format_exam_date(image.exam_date),
                exam_type_label(image.category),
                image.local or "",
                Path(image.file_path).name,
            ]
            for column_index, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, image)
                self.images_table.setItem(row_index, column_index, item)

        self.update_preview()

    def add_image_for_current_patient(self) -> None:
        if self.current_patient is None:
            return

        dialog = AddImageDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            store_patient_image(
                self.config,
                patient=self.current_patient,
                source_path=dialog.source_path,
                classification=dialog.classification,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Falha ao importar imagem", str(exc))
            return

        self.refresh_patient_detail()

    def prepare_rx_for_selected_image(self) -> None:
        selected_image = self.selected_image()
        if self.current_patient is None or selected_image is None:
            return

        source_path = Path(selected_image.file_path)
        if not source_path.exists():
            QMessageBox.warning(self, "Arquivo nao encontrado", str(source_path))
            return

        try:
            source_image = load_source_image(source_path)
        except Exception as exc:
            QMessageBox.warning(self, "Arquivo invalido", str(exc))
            return

        dialog = PrepareRxDialog(
            patient_name=self.current_patient.name,
            source_path=source_path,
            source_image=source_image,
            current_local=selected_image.local or "",
            parent=self,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        with tempfile.TemporaryDirectory(prefix="x_odonto_rx_") as temp_dir:
            processed_path = Path(temp_dir) / "rx_processado.jpeg"
            try:
                processed_image = process_rx_image(
                    dialog.source_image,
                    dialog.header,
                    dialog.crop_box,
                )
                processed_image.save(processed_path, format="JPEG", quality=95)
                destination_path = self.replace_selected_image_file(
                    selected_image,
                    processed_path,
                    dialog.classification,
                )
                update_image(
                    self.config.database_path,
                    image_id=selected_image.id,
                    category=dialog.classification.category_slug,
                    modality=dialog.classification.modality_slug,
                    region=dialog.classification.region_slug,
                    exam_date=dialog.classification.exam_date,
                    local=dialog.classification.normalized_local,
                    file_path=destination_path,
                    original_path=Path(selected_image.original_path)
                    if selected_image.original_path
                    else source_path,
                )
            except Exception as exc:
                QMessageBox.critical(self, "Falha ao preparar RX", str(exc))
                return

        self.refresh_patient_detail()

    def replace_selected_image_file(
        self,
        selected_image: ImageRecord,
        processed_path: Path,
        classification: ImageClassification,
    ) -> Path:
        classification.validate()
        old_path = Path(selected_image.file_path)
        destination_dir = build_destination_dir(self.config, self.current_patient, classification)
        destination_dir.mkdir(parents=True, exist_ok=True)
        desired_path = destination_dir / build_destination_filename(processed_path, classification)
        destination_path = (
            desired_path
            if old_path == desired_path
            else next_available_path(desired_path)
        )

        # shutil.move lida com destino em outro volume (HD externo/rede), onde
        # Path.replace/os.rename falha com "Invalid cross-device link".
        shutil.move(str(processed_path), str(destination_path))
        if old_path != destination_path:
            old_path.unlink(missing_ok=True)
        return destination_path

    def update_preview(self) -> None:
        image = self.selected_image()
        has_image = image is not None
        self.prepare_rx_button.setEnabled(has_image)
        self.fullscreen_button.setEnabled(has_image)
        self.delete_image_button.setEnabled(has_image)

        if image is None:
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText("Nenhuma imagem selecionada")
            return

        path = Path(image.file_path)
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.preview_label.setPixmap(QPixmap())
            self.preview_label.setText(f"Preview indisponivel\n{path.name}")
            return

        scaled = pixmap.scaled(
            self.preview_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.preview_label.setText("")
        self.preview_label.setPixmap(scaled)

    def selected_image(self) -> ImageRecord | None:
        selected = self.images_table.selectedItems()
        if not selected:
            return None
        return selected[0].data(Qt.ItemDataRole.UserRole)

    def show_selected_image_fullscreen(self) -> None:
        image = self.selected_image()
        if image is None:
            return

        path = Path(image.file_path)
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            QMessageBox.warning(self, "Preview indisponivel", path.name)
            return

        dialog = ImagePreviewDialog(path, self)
        dialog.exec()

    def delete_selected_image(self) -> None:
        image = self.selected_image()
        if image is None:
            return

        response = ask_yes_no(
            self,
            "Excluir imagem",
            "Excluir esta imagem do X-Odonto e remover o arquivo da pasta do paciente?",
        )
        if not response:
            return

        # Remove primeiro do indice (fonte da verdade). Um arquivo orfao no disco
        # e menos grave que um registro apontando para um arquivo inexistente.
        removed = delete_image(self.config.database_path, image.id)
        if removed is None:
            QMessageBox.warning(self, "Imagem nao encontrada", "Este registro ja foi removido.")

        path = Path(image.file_path)
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, "Arquivo nao removido", str(exc))

        self.refresh_patient_detail()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.update_preview()

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QWidget {
                font-size: 14px;
            }
            #AppTitle {
                font-size: 24px;
                font-weight: 700;
            }
            #SectionTitle {
                font-size: 18px;
                font-weight: 700;
            }
            #StatusLabel {
                color: #6b7280;
                font-size: 12px;
            }
            #SettingsPanel {
                border: 1px solid #d1d5db;
                border-radius: 6px;
                background: #f9fafb;
            }
            #PreviewPanel {
                border: 1px solid #d1d5db;
                border-radius: 6px;
            }
            #PreviewTitle {
                font-weight: 700;
            }
            QPushButton {
                padding: 7px 12px;
            }
            QLineEdit, QComboBox, QDateEdit {
                padding: 6px;
            }
            """
        )


class ImagePreviewDialog(QDialog):
    def __init__(self, image_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.image_path = image_path
        self.pixmap = QPixmap(str(image_path))
        self.setWindowTitle(image_path.name)
        self.resize(980, 720)

        layout = QVBoxLayout(self)
        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setMinimumSize(640, 420)
        layout.addWidget(self.image_label, 1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.update_image()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.update_image()

    def update_image(self) -> None:
        scaled = self.pixmap.scaled(
            self.image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.image_label.setPixmap(scaled)


class ImportOrganizerDialog(QDialog):
    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.suggestions: list[ImportSuggestion] = []
        self.setWindowTitle("Organizar pasta existente")
        self.resize(1120, 680)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)

        picker = QHBoxLayout()
        self.folder_input = QLineEdit()
        self.folder_input.setReadOnly(True)
        choose_button = QPushButton("Escolher pasta")
        choose_button.clicked.connect(self.choose_folder)
        picker.addWidget(self.folder_input, 1)
        picker.addWidget(choose_button)
        layout.addLayout(picker)

        self.review_table = QTableWidget(0, 7)
        self.review_table.setHorizontalHeaderLabels(
            ["Usar", "Arquivo", "Paciente", "Tipo", "Local", "Data", "Confianca"]
        )
        self.review_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.review_table.verticalHeader().setVisible(False)
        layout.addWidget(self.review_table, 1)

        self.summary_label = QLabel("Escolha uma pasta para revisar os arquivos encontrados.")
        self.summary_label.setObjectName("StatusLabel")
        layout.addWidget(self.summary_label)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        self.copy_button = QPushButton("Copiar selecionados")
        self.copy_button.setEnabled(False)
        self.copy_button.clicked.connect(self.copy_selected)
        buttons.addButton(self.copy_button, QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(self, "Escolher pasta para organizar", "")
        if not selected:
            return

        root = Path(selected)
        self.folder_input.setText(str(root))
        files = scan_import_files(root)
        self.suggestions = [suggest_import(path) for path in files]
        self.populate_table()

    def populate_table(self) -> None:
        self.review_table.setRowCount(len(self.suggestions))
        for row, suggestion in enumerate(self.suggestions):
            selected_item = QTableWidgetItem()
            selected_item.setFlags(selected_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            selected_item.setCheckState(
                Qt.CheckState.Checked if suggestion.selected else Qt.CheckState.Unchecked
            )
            self.review_table.setItem(row, 0, selected_item)

            file_item = QTableWidgetItem(suggestion.source_path.name)
            file_item.setFlags(file_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.review_table.setItem(row, 1, file_item)
            self.review_table.setItem(row, 2, QTableWidgetItem(suggestion.patient_name))
            self.review_table.setCellWidget(row, 3, self._exam_type_combo(suggestion.exam_type))
            self.review_table.setItem(row, 4, QTableWidgetItem(suggestion.local or ""))
            self.review_table.setItem(
                row,
                5,
                QTableWidgetItem(format_exam_date(suggestion.exam_date)),
            )
            confidence_item = QTableWidgetItem(suggestion.confidence)
            confidence_item.setFlags(confidence_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.review_table.setItem(row, 6, confidence_item)

        selected_count = sum(1 for suggestion in self.suggestions if suggestion.selected)
        self.copy_button.setEnabled(bool(self.suggestions))
        self.summary_label.setText(
            f"{len(self.suggestions)} arquivo(s) encontrado(s), {selected_count} selecionado(s)."
        )

    def _exam_type_combo(self, current: str) -> QComboBox:
        combo = QComboBox()
        combo.addItems([*EXAM_TYPES, "Revisar"])
        combo.setCurrentText(current if current in EXAM_TYPES else "Revisar")
        return combo

    def copy_selected(self) -> None:
        suggestions = self.table_suggestions()
        copied = skipped = errors = 0
        for suggestion in suggestions:
            if not suggestion.selected:
                skipped += 1
                continue
            if not suggestion.patient_name or suggestion.exam_type not in EXAM_TYPES:
                skipped += 1
                continue

            try:
                patient = self.ensure_patient(suggestion.patient_name)
                store_patient_image(
                    self.config,
                    patient=patient,
                    source_path=suggestion.source_path,
                    classification=ImageClassification(
                        suggestion.exam_type,
                        suggestion.exam_date,
                        suggestion.local,
                    ),
                )
                copied += 1
            except Exception:
                errors += 1

        QMessageBox.information(
            self,
            "Organizacao concluida",
            f"{copied} copiado(s), {skipped} ignorado(s), {errors} erro(s).",
        )
        if copied:
            self.accept()

    def table_suggestions(self) -> list[ImportSuggestion]:
        suggestions: list[ImportSuggestion] = []
        for row, suggestion in enumerate(self.suggestions):
            selected = self.review_table.item(row, 0).checkState() == Qt.CheckState.Checked
            patient_name = self.review_table.item(row, 2).text()
            exam_type = self.review_table.cellWidget(row, 3).currentText()
            local = self.review_table.item(row, 4).text()
            display_date = self.review_table.item(row, 5).text().strip()
            exam_date = display_date_to_storage(display_date)
            suggestions.append(
                update_suggestion(
                    suggestion,
                    patient_name=patient_name,
                    exam_type=exam_type,
                    local=local,
                    exam_date=exam_date,
                    selected=selected,
                )
            )
        return suggestions

    def ensure_patient(self, patient_name: str) -> Patient:
        try:
            return create_patient(self.config.database_path, patient_name)
        except DuplicatePatientError as exc:
            patient = find_patient_by_slug(self.config.database_path, exc.slug)
            if patient is None:
                raise
            return patient


class SettingsDialog(QDialog):
    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.selected_data_dir: Path | None = None
        self.setWindowTitle("Preferencias")
        self.setMinimumWidth(620)
        self._build()

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        data_dir_row = QHBoxLayout()
        self.data_dir_input = QLineEdit(str(self.config.data_dir))
        self.data_dir_input.setReadOnly(True)
        data_dir_row.addWidget(self.data_dir_input, 1)

        open_button = QPushButton("Abrir pasta")
        open_button.clicked.connect(self.open_data_dir)
        data_dir_row.addWidget(open_button)

        choose_button = QPushButton("Trocar pasta")
        choose_button.clicked.connect(self.choose_data_dir)
        data_dir_row.addWidget(choose_button)

        form.addRow("Armazenamento", data_dir_row)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def open_data_dir(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.config.data_dir)))

    def choose_data_dir(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Escolher pasta de dados do X-Odonto",
            str(self.config.data_dir),
        )
        if not selected:
            return

        self.selected_data_dir = Path(selected)
        self.accept()


class CropPreviewLabel(QLabel):
    def __init__(self) -> None:
        super().__init__("Selecione uma imagem ou PDF")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumSize(520, 360)
        self.setMouseTracking(True)
        self.setObjectName("CropPreview")
        self._source_pixmap: QPixmap | None = None
        self._scaled_pixmap: QPixmap | None = None
        self._image_rect = QRect()
        self._selection: QRect | None = None
        self._drag_start: QPoint | None = None

    def set_source_pixmap(self, pixmap: QPixmap) -> None:
        self._source_pixmap = pixmap
        self._selection = None
        self.update_scaled_pixmap()

    def clear_selection(self) -> None:
        self._selection = None
        self.update()

    def crop_box(self) -> tuple[int, int, int, int] | None:
        if self._source_pixmap is None or self._selection is None or self._selection.isNull():
            return None

        selection = self._selection.normalized().intersected(self._image_rect)
        if selection.width() < 5 or selection.height() < 5:
            return None

        scale_x = self._source_pixmap.width() / self._image_rect.width()
        scale_y = self._source_pixmap.height() / self._image_rect.height()
        return (
            int((selection.left() - self._image_rect.left()) * scale_x),
            int((selection.top() - self._image_rect.top()) * scale_y),
            int((selection.right() - self._image_rect.left()) * scale_x),
            int((selection.bottom() - self._image_rect.top()) * scale_y),
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.update_scaled_pixmap()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._source_pixmap is None or not self._image_rect.contains(event.position().toPoint()):
            return
        self._drag_start = event.position().toPoint()
        self._selection = QRect(self._drag_start, self._drag_start)
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is None:
            return
        self._selection = QRect(self._drag_start, event.position().toPoint())
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._drag_start is None:
            return
        self._selection = QRect(self._drag_start, event.position().toPoint())
        self._drag_start = None
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._scaled_pixmap is None:
            return

        painter = QPainter(self)
        painter.drawPixmap(self._image_rect.topLeft(), self._scaled_pixmap)
        if self._selection is not None:
            painter.setPen(QPen(Qt.GlobalColor.red, 2))
            painter.drawRect(self._selection.normalized().intersected(self._image_rect))

    def update_scaled_pixmap(self) -> None:
        if self._source_pixmap is None:
            self._scaled_pixmap = None
            self._image_rect = QRect()
            self.setText("Selecione uma imagem ou PDF")
            return

        self.setText("")
        self._scaled_pixmap = self._source_pixmap.scaled(
            self.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = (self.width() - self._scaled_pixmap.width()) // 2
        y = (self.height() - self._scaled_pixmap.height()) // 2
        self._image_rect = QRect(x, y, self._scaled_pixmap.width(), self._scaled_pixmap.height())
        self.update()


class PrepareRxDialog(QDialog):
    def __init__(
        self,
        *,
        patient_name: str,
        source_path: Path,
        source_image: Image.Image,
        current_local: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.patient_name = patient_name
        self._source_path = source_path
        self._source_image = source_image
        self.current_local = current_local
        self.setWindowTitle("Preparar RX")
        self.resize(960, 720)
        self._build()
        self.crop_preview.set_source_pixmap(pil_image_to_pixmap(source_image))

    @property
    def source_image(self) -> Image.Image:
        if self._source_image is None:
            raise ValueError("Selecione uma imagem ou PDF.")
        return self._source_image

    @property
    def crop_box(self) -> tuple[int, int, int, int] | None:
        return self.crop_preview.crop_box()

    @property
    def header(self) -> RxHeader:
        return RxHeader(
            patient_name=self.patient_name,
            exam_date=format_exam_date(qt_date_to_storage(self.date_edit.date())),
            teeth=self.local_input.text(),
            record_type=self.record_type_combo.currentText(),
        )

    @property
    def classification(self) -> ImageClassification:
        return ImageClassification(
            exam_type=self.exam_type_combo.currentText(),
            exam_date=qt_date_to_storage(self.date_edit.date()),
            local=self.local_input.text(),
        )

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.file_input = QLineEdit()
        self.file_input.setReadOnly(True)
        self.file_input.setText(str(self._source_path))
        form.addRow("Arquivo", self.file_input)

        self.patient_label = QLabel(self.patient_name)
        form.addRow("Paciente", self.patient_label)

        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(DISPLAY_DATE_FORMAT)
        self.date_edit.setDate(QDate.currentDate())
        form.addRow("Data", self.date_edit)

        self.local_input = QLineEdit()
        self.local_input.setPlaceholderText("Ex.: 11, 21, mandíbula ou região 45/46")
        self.local_input.setText(self.current_local)
        form.addRow("Local", self.local_input)

        self.record_type_combo = QComboBox()
        self.record_type_combo.addItems(["Inicial", "Final"])
        form.addRow("Tipo do registro", self.record_type_combo)

        self.exam_type_combo = QComboBox()
        self.exam_type_combo.setEditable(True)
        self.exam_type_combo.addItems(["RX Periapical", "RX Panoramico"])
        form.addRow("Tipo", self.exam_type_combo)
        layout.addLayout(form)

        self.crop_preview = CropPreviewLabel()
        layout.addWidget(self.crop_preview, 1)

        footer = QHBoxLayout()
        clear_crop_button = QPushButton("Limpar corte")
        clear_crop_button.clicked.connect(self.crop_preview.clear_selection)
        footer.addWidget(clear_crop_button)
        footer.addStretch(1)
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        footer.addWidget(self.buttons)
        layout.addLayout(footer)

    def accept(self) -> None:
        if self._source_image is None:
            QMessageBox.warning(self, "Arquivo obrigatorio", "Selecione uma imagem ou PDF.")
            return

        try:
            self.header.validate()
            self.classification.validate()
            if self.crop_box is not None:
                process_rx_image(self._source_image, self.header, self.crop_box)
        except ValueError as exc:
            QMessageBox.warning(self, "Dados invalidos", str(exc))
            return

        super().accept()


def pil_image_to_pixmap(image: Image.Image) -> QPixmap:
    rgba = image.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimage = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888)
    return QPixmap.fromImage(qimage.copy())


class AddImageDialog(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Adicionar imagem")
        self.setMinimumWidth(520)
        self._source_path: Path | None = None
        self._build()

    @property
    def source_path(self) -> Path:
        if self._source_path is None:
            raise ValueError("Selecione um arquivo.")
        return self._source_path

    @property
    def classification(self) -> ImageClassification:
        exam_date = None
        if not self.no_date_checkbox.isChecked():
            exam_date = qt_date_to_storage(self.date_edit.date())

        return ImageClassification(
            exam_type=self.type_combo.currentText(),
            exam_date=exam_date,
            local=self.local_input.text(),
        )

    def _build(self) -> None:
        layout = QVBoxLayout(self)
        form = QFormLayout()

        file_row = QHBoxLayout()
        self.file_input = QLineEdit()
        self.file_input.setReadOnly(True)
        choose_button = QPushButton("Escolher")
        choose_button.clicked.connect(self.choose_file)
        file_row.addWidget(self.file_input, 1)
        file_row.addWidget(choose_button)
        form.addRow("Arquivo", file_row)

        self.type_combo = QComboBox()
        self.type_combo.setEditable(True)
        self.type_combo.addItems(EXAM_TYPES)
        form.addRow("Tipo", self.type_combo)

        self.local_input = QLineEdit()
        self.local_input.setPlaceholderText("Ex.: 11, 21, mandíbula ou região 45/46")
        form.addRow("Local", self.local_input)

        date_row = QHBoxLayout()
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat(DISPLAY_DATE_FORMAT)
        self.date_edit.setDate(QDate.currentDate())
        self.no_date_checkbox = QCheckBox("Sem data")
        self.no_date_checkbox.toggled.connect(self.date_edit.setDisabled)
        date_row.addWidget(self.date_edit)
        date_row.addWidget(self.no_date_checkbox)
        date_row.addStretch(1)
        form.addRow("Data", date_row)

        layout.addLayout(form)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel | QDialogButtonBox.StandardButton.Ok
        )
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)

    def choose_file(self) -> None:
        file_filter = (
            "Imagens e PDFs (*.png *.jpg *.jpeg *.jfif *.tif *.tiff *.bmp *.webp *.pdf);;"
            "Todos os arquivos (*)"
        )
        path, _filter = QFileDialog.getOpenFileName(
            self,
            "Escolher imagem",
            "",
            file_filter,
        )
        if not path:
            return
        self._source_path = Path(path)
        self.file_input.setText(path)

    def accept(self) -> None:
        if self._source_path is None:
            QMessageBox.warning(self, "Arquivo obrigatorio", "Selecione uma imagem ou PDF.")
            return

        try:
            _classification = self.classification
            _classification.validate()
        except ValueError as exc:
            QMessageBox.warning(self, "Dados invalidos", str(exc))
            return

        super().accept()


def qt_date_to_storage(date: QDate) -> str:
    return date.toString(STORAGE_DATE_FORMAT)


def format_exam_date(exam_date: str | None) -> str:
    if not exam_date:
        return "sem_data"

    date = QDate.fromString(exam_date, STORAGE_DATE_FORMAT)
    if not date.isValid():
        return exam_date
    return date.toString(DISPLAY_DATE_FORMAT)


def display_date_to_storage(display_date: str) -> str | None:
    if not display_date or display_date == "sem_data":
        return None
    date = QDate.fromString(display_date, DISPLAY_DATE_FORMAT)
    if date.isValid():
        return qt_date_to_storage(date)
    date = QDate.fromString(display_date, STORAGE_DATE_FORMAT)
    if date.isValid():
        return qt_date_to_storage(date)
    return None


def ask_yes_no(parent: QWidget, title: str, text: str) -> bool:
    message_box = QMessageBox(parent)
    message_box.setWindowTitle(title)
    message_box.setText(text)
    message_box.setIcon(QMessageBox.Icon.Question)
    cancel_button = message_box.addButton("Cancelar", QMessageBox.ButtonRole.RejectRole)
    yes_button = message_box.addButton("Sim", QMessageBox.ButtonRole.AcceptRole)
    message_box.setDefaultButton(cancel_button)
    message_box.exec()
    return message_box.clickedButton() == yes_button
