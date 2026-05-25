"""Round-trip tests for the minimal PHP serializer."""

from __future__ import annotations

from canvas_export.emitters.moodle._phpserialize import php_serialize


def test_string():
    assert php_serialize("hello") == 's:5:"hello";'


def test_string_byte_length_not_char():
    # "é€": é = 2 bytes, € = 3 bytes → 5 bytes total (not 2 chars)
    assert php_serialize("é€") == 's:5:"é€";'


def test_int_and_bool():
    assert php_serialize(42) == "i:42;"
    assert php_serialize(True) == "b:1;"
    assert php_serialize(False) == "b:0;"


def test_none():
    assert php_serialize(None) == "N;"


def test_dict_string_keys_string_values():
    s = php_serialize({"printheading": "0", "printintro": "0"})
    assert s == 'a:2:{s:12:"printheading";s:1:"0";s:10:"printintro";s:1:"0";}'


def test_dict_string_keys_int_values():
    s = php_serialize({"printheading": 0, "printintro": 1})
    assert s == 'a:2:{s:12:"printheading";i:0;s:10:"printintro";i:1;}'


def test_empty_array():
    assert php_serialize([]) == "a:0:{}"


def test_list_serializes_with_int_keys():
    assert php_serialize(["a", "b"]) == 'a:2:{i:0;s:1:"a";i:1;s:1:"b";}'
