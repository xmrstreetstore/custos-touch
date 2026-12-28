# Settings: SeedSigner's settings_views on its own SettingsDefinition (so the list,
# order, help texts and options are SeedSigner's). Language and Persistent settings
# need translations / a microSD card, which this board doesn't have.
from seedsigner.gui.screens.screen import ButtonOption, ButtonListScreen, WarningScreen
from seedsigner.gui.components import SeedSignerIconConstants as Icons
from seedsigner.models.settings import SettingsConstants as SC
from ssapp import BACK


def settings_menu(app, visibility=SC.VISIBILITY__GENERAL):
    from seedsigner.models.settings_definition import SettingsDefinition
    ADVANCED = ButtonOption("Advanced", right_icon_name=Icons.CHEVRON_RIGHT)
    HARDWARE = ButtonOption("Hardware", right_icon_name=Icons.CHEVRON_RIGHT)
    IO_TEST = ButtonOption("I/O test")
    DONATE = ButtonOption("Donate")
    selected_button = 0
    initial_scroll = 0
    while True:
        entries = SettingsDefinition.get_settings_entries(visibility=visibility)
        button_data = [ButtonOption(e.display_name) for e in entries]
        if visibility == SC.VISIBILITY__GENERAL:
            title = "Settings"
            button_data += [ADVANCED, IO_TEST, DONATE]
        elif visibility == SC.VISIBILITY__ADVANCED:
            title = "Advanced"
            button_data.append(HARDWARE)
        else:
            title = "Hardware"
        from seedsigner.gui.screens.screen import ButtonListScreen as BLS
        screen = BLS(title=title, is_button_text_centered=False, button_data=button_data,
                     selected_button=selected_button, scroll_y_initial_offset=initial_scroll)
        n = screen.display()
        initial_scroll = screen.buttons[0].scroll_y
        screen = None
        if n == BACK:
            return
        selected_button = n
        choice = button_data[n]
        if choice is ADVANCED:
            settings_menu(app, SC.VISIBILITY__ADVANCED)
        elif choice is HARDWARE:
            settings_menu(app, SC.VISIBILITY__HARDWARE)
        elif choice is IO_TEST:
            from seedsigner.gui.screens.settings_screens import IOTestScreen
            app.run_screen(IOTestScreen)
        elif choice is DONATE:
            from seedsigner.gui.screens.settings_screens import DonateScreen
            app.run_screen(DonateScreen)
        elif entries[n].attr_name in (SC.SETTING__LOCALE, SC.SETTING__PERSISTENT_SETTINGS):
            app.not_yet_implemented("Needs a microSD card or translation files; not on this board.")
        else:
            update_entry(app, entries[n])


def update_entry(app, entry):
    """SeedSigner's SettingsEntryUpdateSelectionView."""
    from seedsigner.gui.screens.settings_screens import SettingsEntryUpdateSelectionScreen
    selected = None
    while True:
        initial_value = app.setting(entry.attr_name)
        button_data, checked = [], []
        for i, value in enumerate(entry.selection_options):
            if type(value) == tuple:
                value, display_name = value
            else:
                display_name = value
            button_data.append(ButtonOption(display_name))
            if (type(initial_value) == list and value in initial_value) or value == initial_value:
                checked.append(i)
                if selected is None:
                    selected = i
        if selected is None:
            selected = 0
        ret = app.run_screen(SettingsEntryUpdateSelectionScreen, display_name=entry.display_name,
                             help_text=entry.help_text, button_data=button_data, selected_button=selected,
                             checked_buttons=checked, settings_entry_type=entry.type)
        if ret == BACK:
            if entry.type == SC.TYPE__MULTISELECT and not initial_value:
                # SettingsSelectionRequiredWarningView
                app.run_screen(WarningScreen, title="Invalid Selection", status_headline=None,
                               text="At least one selection is required", button_data=[ButtonOption("Try Again")])
                continue
            return
        value = entry.get_selection_option_value(ret)
        if entry.type == SC.TYPE__MULTISELECT:
            updated = list(initial_value)
            if ret not in checked:
                updated.append(value)
            else:
                updated.remove(value)
        else:
            if value == initial_value:
                return
            updated = value
        app.settings.set_value(attr_name=entry.attr_name, value=updated)
        if entry.attr_name == SC.SETTING__DISPLAY_COLOR_INVERTED:
            from seedsigner.gui.renderer import Renderer
            Renderer.get_instance().disp.invert(enabled=updated == SC.OPTION__ENABLED)
        if entry.type != SC.TYPE__MULTISELECT:
            return
        selected = ret
