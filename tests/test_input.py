from __future__ import annotations

import unittest
from types import SimpleNamespace

from app.input.keyboard_listener import KeyEventAggregator


def char_key(char: str, vk: int) -> SimpleNamespace:
    """Mimic pynput.keyboard.KeyCode."""
    return SimpleNamespace(char=char, vk=vk)


def special_key(name: str, vk: int) -> SimpleNamespace:
    """Mimic a pynput.keyboard.Key enum member."""
    return SimpleNamespace(name=name, value=SimpleNamespace(vk=vk))


SHIFT_L = special_key("shift", 160)
SHIFT_R = special_key("shift_r", 161)
CTRL_L = special_key("ctrl_l", 162)
WIN = special_key("cmd", 91)
TAB = special_key("tab", 9)
SPACE = special_key("space", 32)


class FakeKeyState:
    """Physical keyboard state controlled by the test."""

    def __init__(self) -> None:
        self.down_vks: set[int] = set()
        self.down_modifiers: set[str] = set()

    def is_vk_down(self, vk: int) -> bool:
        return vk in self.down_vks

    def is_modifier_down(self, modifier_name: str) -> bool:
        return modifier_name in self.down_modifiers


def key_totals(aggregator: KeyEventAggregator) -> dict[str, int]:
    totals: dict[str, int] = {}
    for (_minute, code, _label, _kind), count in aggregator.drain().keys.items():
        totals[code] = totals.get(code, 0) + count
    return totals


def combo_totals(aggregator: KeyEventAggregator) -> dict[str, int]:
    totals: dict[str, int] = {}
    for (_minute, combo), count in aggregator.drain().combos.items():
        totals[combo] = totals.get(combo, 0) + count
    return totals


class AutoRepeatTests(unittest.TestCase):
    def test_holding_a_key_counts_once(self) -> None:
        agg = KeyEventAggregator()
        for _ in range(20):
            agg.handle_press(char_key("a", 65))
        agg.handle_release(char_key("a", 65))
        agg.handle_press(char_key("a", 65))
        agg.handle_release(char_key("a", 65))
        self.assertEqual(key_totals(agg), {"KeyA": 2})

    def test_holding_shift_while_typing_counts_shift_once(self) -> None:
        agg = KeyEventAggregator()
        for _ in range(15):
            agg.handle_press(SHIFT_L)
        for char, vk in (("H", 72), ("I", 73)):
            agg.handle_press(char_key(char, vk))
            agg.handle_release(char_key(char, vk))
        agg.handle_release(SHIFT_L)
        self.assertEqual(key_totals(agg), {"ShiftLeft": 1, "KeyH": 1, "KeyI": 1})

    def test_keys_without_vk_are_always_counted(self) -> None:
        agg = KeyEventAggregator()
        agg.handle_press("a")
        agg.handle_press("a")
        self.assertEqual(key_totals(agg), {"KeyA": 2})

    def test_missed_release_is_recovered_from_physical_state(self) -> None:
        state = FakeKeyState()
        agg = KeyEventAggregator(state)
        state.down_vks = {76}
        agg.handle_press(char_key("l", 76))
        # Release of L is lost (e.g. screen locked); later another key is pressed.
        state.down_vks = {65}
        agg.handle_press(char_key("a", 65))
        agg.handle_release(char_key("a", 65))
        state.down_vks = {76}
        agg.handle_press(char_key("l", 76))
        self.assertEqual(key_totals(agg), {"KeyL": 2, "KeyA": 1})


class StuckModifierTests(unittest.TestCase):
    def test_win_l_then_lost_release_does_not_pollute_later_keys(self) -> None:
        state = FakeKeyState()
        agg = KeyEventAggregator(state)
        state.down_modifiers = {"Win"}
        state.down_vks = {91, 76}
        agg.handle_press(WIN)
        agg.handle_press(char_key("l", 76))
        # Screen locks: Win and L are released on the secure desktop, unseen.
        state.down_modifiers = set()
        state.down_vks = {72}
        agg.handle_press(char_key("h", 72))
        self.assertEqual(combo_totals(agg), {"Win+L": 1})
        self.assertEqual(agg.combo_tracker.modifiers, set())

    def test_stuck_shift_does_not_turn_digits_into_symbols(self) -> None:
        state = FakeKeyState()
        agg = KeyEventAggregator(state)
        state.down_modifiers = {"Shift"}
        agg.handle_press(SHIFT_L)
        state.down_modifiers = set()  # release missed
        agg.handle_press(char_key("1", 49))
        self.assertEqual(agg.drain().symbols, {})

    def test_without_probe_modifiers_follow_events(self) -> None:
        agg = KeyEventAggregator()
        agg.handle_press(CTRL_L)
        agg.handle_press(char_key("\x03", 67))
        self.assertEqual(combo_totals(agg), {"Ctrl+C": 1})


class ShiftComboRuleTests(unittest.TestCase):
    def press_with(self, modifiers: list, key) -> KeyEventAggregator:
        agg = KeyEventAggregator()
        for modifier in modifiers:
            agg.handle_press(modifier)
        agg.handle_press(key)
        return agg

    def test_shift_plus_letter_is_typing(self) -> None:
        self.assertEqual(combo_totals(self.press_with([SHIFT_L], char_key("A", 65))), {})

    def test_shift_plus_digit_is_symbol_not_combo(self) -> None:
        agg = self.press_with([SHIFT_L], char_key("!", 49))
        counts = agg.drain()
        self.assertEqual(dict(counts.combos), {})
        self.assertEqual([symbol for (_m, symbol) in counts.symbols], ["!"])

    def test_shift_plus_space_is_typing(self) -> None:
        self.assertEqual(combo_totals(self.press_with([SHIFT_L], SPACE)), {})

    def test_shift_plus_function_key_is_combo(self) -> None:
        self.assertEqual(combo_totals(self.press_with([SHIFT_L], TAB)), {"Shift+Tab": 1})

    def test_ctrl_shift_letter_is_combo(self) -> None:
        agg = self.press_with([CTRL_L, SHIFT_L], char_key("\x14", 84))
        self.assertEqual(combo_totals(agg), {"Ctrl+Shift+T": 1})

    def test_left_and_right_shift_are_tracked_separately(self) -> None:
        agg = KeyEventAggregator()
        agg.handle_press(SHIFT_L)
        agg.handle_press(SHIFT_R)
        agg.handle_release(SHIFT_R)
        agg.handle_press(TAB)
        self.assertEqual(combo_totals(agg), {"Shift+Tab": 1})


class PauseTests(unittest.TestCase):
    def test_paused_counts_nothing_but_tracks_modifiers(self) -> None:
        agg = KeyEventAggregator()
        agg.set_paused(True)
        agg.handle_press(CTRL_L)
        agg.handle_press(char_key("\x03", 67))
        agg.set_paused(False)
        self.assertEqual(key_totals(agg), {})
        agg.handle_release(char_key("\x03", 67))
        agg.handle_press(char_key("\x16", 86))
        self.assertEqual(combo_totals(agg), {"Ctrl+V": 1})


class NumpadTests(unittest.TestCase):
    def press(self, key, extended: bool | None = None) -> dict[str, int]:
        agg = KeyEventAggregator()
        agg.handle_press(key, extended)
        return key_totals(agg)

    def test_numpad_digit_with_numlock_on(self) -> None:
        # pynput reports no character for VK_NUMPAD1.
        self.assertEqual(self.press(char_key(None, 97), extended=False), {"Numpad1": 1})

    def test_numpad_operators_are_not_main_keys(self) -> None:
        # pynput translates these to "*", "+", "-", "/" which look like main-row keys.
        self.assertEqual(self.press(char_key("*", 106)), {"NumpadMultiply": 1})
        self.assertEqual(self.press(char_key("+", 107)), {"NumpadAdd": 1})
        self.assertEqual(self.press(char_key("-", 109)), {"NumpadSubtract": 1})
        self.assertEqual(self.press(char_key("/", 111), extended=True), {"NumpadDivide": 1})

    def test_numpad_with_numlock_off_is_told_apart_from_navigation(self) -> None:
        end = special_key("end", 35)
        self.assertEqual(self.press(end, extended=False), {"Numpad1": 1})
        self.assertEqual(self.press(end, extended=True), {"End": 1})
        self.assertEqual(self.press(char_key(None, 12), extended=False), {"Numpad5": 1})

    def test_numpad_enter_uses_extended_flag(self) -> None:
        enter = special_key("enter", 13)
        self.assertEqual(self.press(enter, extended=True), {"NumpadEnter": 1})
        self.assertEqual(self.press(enter, extended=False), {"Enter": 1})
        self.assertEqual(self.press(enter), {"Enter": 1})

    def test_main_row_keys_unchanged(self) -> None:
        self.assertEqual(self.press(char_key("8", 56), extended=False), {"Digit8": 1})
        self.assertEqual(self.press(char_key("-", 189), extended=False), {"Minus": 1})


class ListenerFlagTests(unittest.TestCase):
    def test_flags_are_matched_to_callbacks_in_order(self) -> None:
        from app.input.keyboard_listener import KeyboardListener

        agg = KeyEventAggregator()
        listener = KeyboardListener(agg)
        hook = lambda vk, flags: SimpleNamespace(vkCode=vk, flags=flags)  # noqa: E731
        # Two hook events arrive before either callback runs.
        listener._win32_filter(0x100, hook(13, 0x01))  # numpad Enter
        listener._win32_filter(0x100, hook(35, 0x01))  # navigation End
        listener._on_press(special_key("enter", 13))
        listener._on_press(special_key("end", 35))
        self.assertEqual(key_totals(agg), {"NumpadEnter": 1, "End": 1})

    def test_win32_filter_drops_vk_packet(self) -> None:
        from app.input.keyboard_listener import KeyboardListener, VK_PACKET

        agg = KeyEventAggregator()
        listener = KeyboardListener(agg)
        hook = SimpleNamespace(vkCode=VK_PACKET, flags=0)
        self.assertFalse(listener._win32_filter(0x100, hook))
        self.assertEqual(len(listener._flags), 0)


class PrivacyAndModifierEdgeTests(unittest.TestCase):
    def test_vk_packet_and_non_ascii_text_are_never_recorded(self) -> None:
        agg = KeyEventAggregator()
        # Simulate IME / emoji / SendInput(KEYEVENTF_UNICODE) events.
        agg.handle_press(char_key("你", None))
        agg.handle_press(char_key("好", 0xE7))
        agg.handle_press(char_key("😀", None))
        agg.handle_press("中")
        counts = agg.drain()
        self.assertEqual(dict(counts.keys), {})
        self.assertEqual(dict(counts.combos), {})
        self.assertEqual(dict(counts.symbols), {})

    def test_ctrl_bracket_uses_physical_vk_not_control_char(self) -> None:
        agg = KeyEventAggregator()
        agg.handle_press(CTRL_L)
        agg.handle_press(char_key("\x1b", 219))
        agg.handle_release(char_key("\x1b", 219))
        agg.handle_press(char_key("\x1d", None))
        counts = agg.drain()
        codes = {code for (_m, code, _l, _k) in counts.keys}
        combos = {combo for (_m, combo) in counts.combos}
        self.assertIn("BracketLeft", codes)
        self.assertIn("BracketRight", codes)
        self.assertEqual(combos, {"Ctrl+[", "Ctrl+]"})

    def test_right_alt_gr_maps_to_alt_right_modifier(self) -> None:
        agg = KeyEventAggregator()
        alt_gr = special_key("alt_gr", 165)
        agg.handle_press(alt_gr)
        agg.handle_press(TAB)
        agg.handle_release(TAB)
        agg.handle_release(alt_gr)
        counts = agg.drain()
        keys = {code: count for (_m, code, _l, _k), count in counts.keys.items()}
        combos = {combo: count for (_m, combo), count in counts.combos.items()}
        self.assertEqual(keys, {"AltRight": 1, "Tab": 1})
        self.assertEqual(combos, {"Alt+Tab": 1})

    def test_reset_input_state_clears_held_keys_and_modifiers(self) -> None:
        agg = KeyEventAggregator()
        agg.handle_press(CTRL_L)
        agg.handle_press(char_key("a", 65))
        agg.reset_input_state()
        self.assertEqual(agg.combo_tracker.modifiers, set())
        agg.handle_press(char_key("a", 65))
        self.assertEqual(key_totals(agg), {"ControlLeft": 1, "KeyA": 2})

    def test_ctrl_shift_digit_does_not_infer_symbol(self) -> None:
        agg = KeyEventAggregator()
        agg.handle_press(CTRL_L)
        agg.handle_press(SHIFT_L)
        agg.handle_press(char_key("!", 49))
        counts = agg.drain()
        self.assertEqual([combo for (_m, combo) in counts.combos], ["Ctrl+Shift+1"])
        self.assertEqual(dict(counts.symbols), {})

    def test_left_right_modifier_probe_clears_stuck_side_independently(self) -> None:
        class SideProbe:
            def __init__(self, down_vks: set[int]) -> None:
                self.down_vks = down_vks

            def is_vk_down(self, vk: int) -> bool:
                return vk in self.down_vks

            def is_modifier_down(self, modifier_name: str) -> bool:
                return bool(self.down_vks)

            def is_modifier_code_down(self, code: str, modifier_name: str) -> bool:
                from app.input.key_state import _MODIFIER_CODE_VKS

                return _MODIFIER_CODE_VKS.get(code, -1) in self.down_vks

        probe = SideProbe({0xA0})  # ShiftLeft down
        agg = KeyEventAggregator(probe)
        agg.handle_press(SHIFT_L)
        # ShiftLeft release missed; later user holds ShiftRight and releases it.
        probe.down_vks = {0xA1, 9}
        agg.handle_press(SHIFT_R)
        agg.handle_press(TAB)
        agg.handle_release(TAB)
        probe.down_vks = set()
        agg.handle_release(SHIFT_R)
        self.assertEqual(agg.combo_tracker.modifiers, set())

    def test_same_key_after_stale_missed_release_recovers(self) -> None:
        now = [100.0]
        agg = KeyEventAggregator(clock=lambda: now[0])
        agg.handle_press(char_key("l", 76))
        # Release missed across lock screen; user returns 5 seconds later and presses L first.
        now[0] += 5.0
        agg.handle_press(char_key("l", 76))
        self.assertEqual(key_totals(agg), {"KeyL": 2})


if __name__ == "__main__":
    unittest.main()
