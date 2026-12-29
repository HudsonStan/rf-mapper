"""Translate presentation strings only. Stored identifiers stay language independent."""
from .english import EN

LANGUAGES = {"en": "English", "cs": "Čeština"}
_language = "en"
_translator = None


def tr(message):
    return EN.get(message, message) if _language == "en" else message


def language():
    return _language


def preferences():
    from PySide6.QtCore import QSettings
    # The Windows bootstrapper reads the same per-user value before loading Qt.
    return QSettings(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, "RF-mapper", "Preferences")


def set_language(code, *, remember=False):
    from PySide6.QtCore import QCoreApplication, QLibraryInfo, QLocale, QTranslator

    global _language, _translator
    _language = code if code in LANGUAGES else "en"
    if remember:
        settings = preferences()
        settings.setValue("language", _language)
        settings.sync()
    QLocale.setDefault(QLocale("cs_CZ" if _language == "cs" else "en_US"))
    app = QCoreApplication.instance()
    if app is None:
        return
    if _translator is not None:
        app.removeTranslator(_translator)
        _translator = None
    if _language == "cs":
        translator = QTranslator()
        if translator.load("qtbase_cs", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(translator)
            _translator = translator
