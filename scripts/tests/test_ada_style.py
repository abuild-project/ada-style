#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Matthias Weidle
# SPDX-License-Identifier: GPL-2.0-or-later

"""Verify the style checker's exit codes and exact diagnostic locations."""

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest


CHECKER = Path(__file__).resolve().parents[1] / "check_ada_style.py"
ALL_RULES = (
    "with-layout", "profile-opening", "formal-layout", "body-is", "package-is",
    "named-actual-layout", "arrow-alignment", "colon-alignment",
    "subprogram-separator", "contract-comment", "contract-comment-gap",
    "final-newline", "control-block-gap", "declare-block-gap",
)
DIVIDER = "   " + "-" * 73 + "\n"
PACKAGE_BODY = """package body Probe is
   procedure First
   is
   begin
      null;
   end First;

{separator}   procedure Second
   is
   begin
      null;
   end Second;
end Probe;
"""


def write_profile(path, *, source_dirs=("src",), rules=ALL_RULES,
                  package_is_allows_multiline_aspects=False,
                  separator_widths=(73,)):
    path.write_text(
        f"source_dirs = {json.dumps(source_dirs)}\n"
        f"rules = {json.dumps(rules)}\n"
        f"package_is_allows_multiline_aspects = "
        f"{json.dumps(package_is_allows_multiline_aspects)}\n"
        f"separator_widths = {json.dumps(separator_widths)}\n",
        encoding="utf-8")


class AdaStyleTests(unittest.TestCase):
    def run_checker(self, source, filename="probe.adb", **settings):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / filename
            profile = Path(directory) / "style.toml"
            path.write_text(source, encoding="utf-8")
            write_profile(profile, **settings)
            return subprocess.run([sys.executable, CHECKER,
                                   "--profile", profile, path],
                                  text=True, capture_output=True, check=False)

    def test_valid_layout(self):
        result = self.run_checker(
            """procedure Probe
is
   procedure Handle
     (Left  : Integer;
      Right : Integer)
     with Pre => Left < Right
   --  The body starts after this comment.
   is
   begin
      null;
   end Handle;
   procedure Empty is null;
   function F return Integer is (0);
   Text : constant String := "Handle (Left => 0, Right => 1)";
   Pair : constant array (1 .. 2) of Integer :=
     (1 => 10, 2 => 20);
begin
   Handle (Left => 0, Right => F);
   Handle
     (Left  => 0,
      Right => F);
end Probe;
""")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_violations_in_profiles_and_multiline_calls(self):
        result = self.run_checker(
            """procedure Probe is
   procedure Handle (Left, Right : Integer; Fn : access function
     (X : Integer; Y : Integer) return Boolean); --  Accept a callback.

   procedure Handle
     (Left  : Integer;
      Right : Integer;
      Fn    : access function
        (X : Integer;
         Y : Integer) return Boolean)
     with Pre => Left < Right is
   begin
      null;
   end Handle;
begin
   Handle (Left => 0, Right => 1,
           Fn => null);
end Probe;
""")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        locations = re.findall(
            r"^.*probe\.adb:(\d+):(\d+): .* \[([\w-]+)\]$",
            result.stdout, re.MULTILINE)
        self.assertCountEqual(
            [(int(line), int(col), rule) for line, col, rule in locations],
            [(1, 17, "body-is"), (2, 21, "profile-opening"),
             (2, 22, "formal-layout"),
             (2, 28, "formal-layout"), (2, 45, "formal-layout"),
             (3, 7, "formal-layout"), (3, 20, "formal-layout"),
             (11, 31, "body-is"), (16, 12, "named-actual-layout"),
             (16, 23, "named-actual-layout")])

    def test_formal_after_multiline_default(self):
        source = """package Probe is
   procedure Handle
     (First  : Integer :=
        Default_Value (1); Second : Integer);
   --  Process a pair of values.
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:4:28:", result.stdout)
        self.assertIn("formal-layout: 1", result.stdout)

        separated = source.replace("; Second", ";\n      Second")
        result = self.run_checker(separated, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_context_with_clauses_use_one_package_per_line(self):
        source = """limited private with Ada.Text_IO;
with Ada.Streams;
package Probe with Preelaborate is
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        edited = source.replace(
            "with Ada.Streams;",
            "with Ada.Streams,\n     Ada.Containers; with Ada.Strings;")
        result = self.run_checker(edited, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:3:6:", result.stdout)
        self.assertIn("probe.ads:3:22:", result.stdout)
        self.assertIn("with-layout: 2", result.stdout)

    def test_multiline_profile_opening_follows_header_with_two_spaces(self):
        source = """package Probe is
   overriding procedure Handle
     (First  : Integer;
      Second : Integer);
   --  Process a pair of values.
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        for opening in ("Handle (", "Handle\n    (", "Handle\n      (",
                        "Handle\n\n     ("):
            with self.subTest(opening=opening):
                edited = source.replace("Handle\n     (", opening)
                result = self.run_checker(edited, "probe.ads")
                self.assertEqual(result.returncode, 1,
                                 result.stdout + result.stderr)
                self.assertIn("profile-opening: 1", result.stdout)

    def test_multiline_access_profile(self):
        source = """package Probe is
   type Callback is access function
     (Value : Integer)
      return Boolean;
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        edited = source.replace("     (Value", "      (Value")
        result = self.run_checker(edited, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:3:7:", result.stdout)
        self.assertIn("profile-opening: 1", result.stdout)

    def test_profile_opening_ignores_a_return_only_wrap(self):
        source = """package Probe is
   function Read (Value : Integer)
      return Integer;
   --  Return the current value.
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("profile-opening: 0", result.stdout)

        edited = source.replace(" (Value", "\n      (Value")
        result = self.run_checker(edited, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:3:7:", result.stdout)
        self.assertIn("profile-opening: 1", result.stdout)

    def test_profile_can_allow_multiline_package_aspects(self):
        source = """package Probe
  with Pure
is
end Probe;
"""
        result = self.run_checker(
            source, "probe.ads", package_is_allows_multiline_aspects=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("package-is: 0", result.stdout)

        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("package-is: 1", result.stdout)

    def test_profile_accepts_both_configured_separator_widths(self):
        for width in (69, 70, 73):
            with self.subTest(width=width):
                source = PACKAGE_BODY.format(
                    separator="   " + "-" * width + "\n")
                result = self.run_checker(source, "probe.adb",
                                          separator_widths=(70, 73))
                expected = int(width == 69)
                self.assertEqual(result.returncode, expected,
                                 result.stdout + result.stderr)
                self.assertIn(f"subprogram-separator: {expected}",
                              result.stdout)
                if expected:
                    self.assertIn("one line of 70 or 73 hyphens", result.stdout)

    def test_disabled_rules_are_omitted_from_findings_and_summary(self):
        source = "procedure Probe is\nbegin\n   null;\nend Probe;\n"
        result = self.run_checker(source, rules=("final-newline",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("final-newline: 0", result.stdout)
        self.assertNotIn("body-is", result.stdout)

        result = self.run_checker(source.rstrip("\n"), rules=("final-newline",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("final-newline: 1", result.stdout)

    def test_package_is_stays_on_name_line(self):
        source = """package body Probe.Child is
   package Nested with Preelaborate is
   end Nested;

   generic
   package Generic_Nested is
   end Generic_Nested;

   package Instance
   is new Generic_Nested;
   package Alias renames Nested;
end Probe.Child;
"""
        result = self.run_checker(source)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        edited = source.replace("Probe.Child is", "Probe.Child\nis")
        edited = edited.replace("Preelaborate is", "Preelaborate\n   is")
        edited = edited.replace("Generic_Nested is", "Generic_Nested\n   is")
        result = self.run_checker(edited)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for line, column in ((2, 1), (4, 4), (9, 4)):
            self.assertIn(f"probe.adb:{line}:{column}:", result.stdout)
        self.assertIn("package-is: 3", result.stdout)

    def test_package_body_separator(self):
        for separator in ("", "   ----------\n   -- Second --\n"
                          "   ----------\n", DIVIDER.rstrip() + "-\n",
                          DIVIDER * 2):
            with self.subTest(separator=separator):
                result = self.run_checker(
                    PACKAGE_BODY.format(separator=separator))
                self.assertEqual(result.returncode, 1,
                                 result.stdout + result.stderr)
                self.assertIn("subprogram-separator: 1", result.stdout)

        result = self.run_checker(PACKAGE_BODY.format(separator=DIVIDER + "\n"))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        intervening_decl = PACKAGE_BODY.format(separator="   Count : Integer;\n\n")
        result = self.run_checker(intervening_decl)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_contract_comment_can_precede_or_follow_a_declaration(self):
        result = self.run_checker(
            """package Probe is
   --  Reset the current state.
   procedure Reset;

   function Read_Value return Integer;
   --  Return the current value.
   --
   --  Raise Constraint_Error if no value has been set.

   procedure Done; --  End the current operation.
end Probe;
""", "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_contract_comment_uses_file_lines_after_header_comments(self):
        source = """--  Package documentation.

--  Header paragraph.

package Probe is
   procedure Reset;
   --  Reset the current state.
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        missing = source.replace("   --  Reset the current state.\n", "")
        result = self.run_checker(missing, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:6:4:", result.stdout)
        self.assertIn("contract-comment: 1", result.stdout)

    def test_contract_comment_must_be_adjacent_and_have_text(self):
        result = self.run_checker(
            """package Probe is
   --  This comment is detached.

   procedure Reset;
   -------------------------------------------------------------------------

   procedure Copy;
   --
end Probe;
""", "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:4:4:", result.stdout)
        self.assertIn("probe.ads:7:4:", result.stdout)
        self.assertIn("contract-comment: 2", result.stdout)

    def test_adjacent_declarations_do_not_share_a_contract_comment(self):
        result = self.run_checker(
            """package Probe is
   procedure Reset;
   --  Reset the current state.
   procedure Copy;
end Probe;
""", "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:2:4:", result.stdout)
        self.assertIn("probe.ads:4:4:", result.stdout)
        self.assertIn("contract-comment-gap: 1", result.stdout)
        self.assertIn("contract-comment: 1", result.stdout)

    def test_inline_contract_continuation_belongs_to_the_first_declaration(self):
        source = """package Probe is
   procedure Reset; --  Reset the current
   --  state.
   procedure Copy;
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:4:4: Add an adjacent contract comment",
                      result.stdout)
        self.assertIn("contract-comment: 1", result.stdout)
        self.assertIn("contract-comment-gap: 1", result.stdout)

        separated = source.replace("   procedure Copy;",
                                   "\n   --  Copy the state.\n   procedure Copy;")
        result = self.run_checker(separated, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_contract_comment_gap_before_declaration_after_pragma(self):
        source = """package Probe is
   procedure Reset;
   --  Reset the current state.
   pragma Inline (Reset);
   procedure Copy; --  Copy the current state.
end Probe;
"""
        result = self.run_checker(source, "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("contract-comment-gap: 1", result.stdout)

        separated = source.replace("   procedure Copy", "\n   procedure Copy")
        result = self.run_checker(separated, "probe.ads")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_generic_and_combined_declaration_contracts(self):
        result = self.run_checker(
            """package Probe is
   procedure Reset is null;

   function Read_Value return Integer is (0);

   generic
      with procedure Report;
   procedure Use_Reporter;
end Probe;
""", "probe.ads")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for line in (2, 4, 6):
            self.assertIn(f"probe.ads:{line}:4:", result.stdout)
        self.assertIn("contract-comment: 3", result.stdout)

    def test_local_forward_declaration_requires_a_contract_comment(self):
        result = self.run_checker(
            """procedure Probe
is
begin
   declare
      procedure Reset;
      procedure Reset
      is
      begin
         null;
      end Reset;
   begin
      Reset;
   end;
end Probe;
""")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.adb:5:7:", result.stdout)
        self.assertIn("contract-comment: 1", result.stdout)
        self.assertIn("subprogram-separator: 0", result.stdout)

    def test_final_newline(self):
        source = "procedure Probe\nis\nbegin\n   null;\nend Probe;"
        result = self.run_checker(source)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.adb:5:11:", result.stdout)
        self.assertIn("final-newline: 1", result.stdout)

        result = self.run_checker(source + "\n")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_next_argument_shares_last_line_of_previous_value(self):
        result = self.run_checker(
            """procedure Probe
is
begin
   Handle
     (Read_Value
        (Item => 42), Result => 1);
end Probe;
""")
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.adb:6:23:", result.stdout)
        self.assertIn("named-actual-layout: 1", result.stdout)

    def test_arrow_alignment_in_labels_array(self):
        source = """package Probe is
   Labels : constant array (States.Outcome) of Unbounded_String :=
     (States.Current     => U ("up to date"),
      States.Need_Update => U ("need update"),
      States.Need_Push   => U ("need push"),
      States.Need_Both   => U ("need update and push"),
      States.Need_Rebuild => U ("need rebuild"),
      States.Other_Local => U ("other local state"),
      States.Missing     => U ("missing"),
      States.Not_Checked => U ("not checked"));
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:7:27:", result.stdout)
        self.assertIn("arrow-alignment: 1", result.stdout)

        aligned = re.sub(r"(States\.(?!Need_Rebuild\b)\w+ +)=>", r"\1 =>", source)
        result = self.run_checker(aligned, "probe.ads", rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_arrow_alignment_in_named_calls(self):
        source = """procedure Probe
is
begin
   Handle (First => 1, Second => 2);
   Handle (First => 1, Second => 2,
           Third => 3);
   Handle
     (First => 1,
      Second => 2);
end Probe;
"""
        result = self.run_checker(source, rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.adb:9:14:", result.stdout)
        self.assertIn("arrow-alignment: 1", result.stdout)

        aligned = source.replace("     (First =>", "     (First  =>")
        result = self.run_checker(aligned, rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_arrow_alignment_covers_arrays_and_records(self):
        source = """package Probe is
   type Index is (First, Last);
   type Vector is array (Index) of Integer;
   type Pair is record
      First : Integer;
      Last  : Integer;
   end record;

   Items : constant Vector :=
     (First => 1,
      Last => 2);
   Fields : constant Pair :=
     (First => 1,
      Last => 2);
   Qualified : constant Vector :=
     Vector'(First => 1,
             Last => 2);
   Bracketed : constant Vector :=
     [First => 1,
      Last => 2];
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:11:12:", result.stdout)
        self.assertIn("probe.ads:14:12:", result.stdout)
        self.assertIn("probe.ads:17:19:", result.stdout)
        self.assertIn("probe.ads:20:12:", result.stdout)
        self.assertIn("arrow-alignment: 4", result.stdout)

    def test_arrow_alignment_includes_others_before_wrapped_values(self):
        source = """package Probe is
   type Triple is record
      X : Integer;
      Y : Integer;
      Z : Integer;
   end record;
   Wrapped : constant Triple :=
     (X => 1,
      others =>
        2);
   Crowded : constant Triple :=
     (X => 1, Y => 2,
      others => 3);
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:9:14:", result.stdout)
        self.assertIn("arrow-alignment: 1", result.stdout)

    def test_arrow_alignment_in_extension_and_delta_aggregates(self):
        source = """package Probe is
   type Parent is tagged record
      Value : Integer;
   end record;
   type Child is new Parent with record
      Short : Integer;
      Longer : Integer;
   end record;
   Root : constant Parent := (Value => 0);
   Extended : constant Child :=
     (Root with
      Short => 1,
      Longer => 2);
   Updated : constant Child :=
     (Extended with delta
      Short => 1,
      Longer => 2);
   type Vector is array (1 .. 2) of Integer;
   Base : constant Vector := (1, 2);
   Bracketed : constant Vector :=
     [Base with delta 1 => 3,
      2  => 4];
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for line, column in ((13, 14), (17, 14), (22, 10)):
            self.assertIn(f"probe.ads:{line}:{column}:", result.stdout)
        self.assertIn("arrow-alignment: 3", result.stdout)

    def test_arrow_alignment_skips_positional_array_elements(self):
        source = """package Probe is
   Items : constant array (1 .. 3) of Integer :=
     (1,
       2,
      3);
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("arrow-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_colon_alignment_in_function_and_procedure_profiles(self):
        source = """package Probe is
   function Read
     (Key : Integer;
      Default : Integer) return Integer;

   procedure Write
     (Item : Integer;
      Result : out Integer);

   procedure Compact (A : Integer; Long : Integer);
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:4:15:", result.stdout)
        self.assertIn("probe.ads:8:14:", result.stdout)
        self.assertIn("colon-alignment: 2", result.stdout)

        aligned = source.replace("(Key :", "(Key     :")
        aligned = aligned.replace("(Item :", "(Item   :")
        result = self.run_checker(aligned, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_colon_alignment_in_record_field_groups(self):
        source = """package Probe is
   type Payload (Variant : Boolean) is record
      Item : Integer;
      Long_Field : Integer;

      Row : Integer;
      case Variant is
         when True =>
            A : Integer;
            Longer : Integer;
         when False =>
            Other : Integer;
      end case;
   end record;
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:4:18:", result.stdout)
        self.assertIn("probe.ads:10:20:", result.stdout)
        self.assertIn("colon-alignment: 2", result.stdout)

        aligned = source.replace("Item :", "Item       :")
        aligned = aligned.replace("A :", "A      :")
        result = self.run_checker(aligned, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_standalone_comments_split_object_and_record_groups(self):
        source = """package Probe is
   X : Integer;
   Y : Integer;
   --  Extents of the object.
   Width : Natural;
   Depth : Natural;

   type Pair is record
      X : Integer;
      Y : Integer;
      --  Extents of the record.
      Width : Natural;
      Depth : Natural;
   end record;
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("colon-alignment: 0", result.stdout)

    def test_inline_comments_keep_object_and_record_groups_together(self):
        source = """package Probe is
   Short : Integer; --  Comment on the preceding object.
   Longer : Integer;
   type Pair is record
      Short : Integer; --  Comment on the preceding field.
      Longer : Integer;
   end record;
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.ads:3:11:", result.stdout)
        self.assertIn("probe.ads:6:14:", result.stdout)
        self.assertIn("colon-alignment: 2", result.stdout)

    def test_colon_alignment_in_configuration_variables(self):
        source = """package Probe is
   Configured_Manager_Path : Unbounded_String;
   Configured_Socket_Dir   : Unbounded_String;
   Configured_Socket_Timeout : Duration := 3.0;
   Configured_Buffer_Size    : Positive := 128 * 1024;
   Configured_Environment    : Environment_Vectors.Vector;
   Is_Configured             : Boolean := False;
   --  Lifecycle state is written only by caller-serialized Initialize,
   --  Restart and Cleanup calls. Run does not access this state.
end Probe;
"""
        result = self.run_checker(source, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for line in range(4, 8):
            self.assertIn(f"probe.ads:{line}:30:", result.stdout)
        self.assertIn("colon-alignment: 4", result.stdout)

        aligned = source.replace("Configured_Manager_Path :",
                                 "Configured_Manager_Path   :")
        aligned = aligned.replace("Configured_Socket_Dir   :",
                                  "Configured_Socket_Dir     :")
        result = self.run_checker(aligned, "probe.ads", rules=("colon-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_object_colon_alignment_keeps_declaration_groups_separate(self):
        source = """procedure Probe
is
   Low  : Integer;
   High : constant Integer := 2;

   Count      : Integer;
   Long_Count : Integer;
   subtype Count_Type is Integer;
   Width : Integer;
   Depth : Integer;
begin
   declare
      X : Integer;
      Y : Integer;
   begin
      null;
   end;
end Probe;
"""
        result = self.run_checker(source, rules=("colon-alignment",))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        edited = source.replace("Y :", "Y  :")
        result = self.run_checker(edited, rules=("colon-alignment",))
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("probe.adb:14:10:", result.stdout)
        self.assertIn("colon-alignment: 1", result.stdout)

    def test_parse_error_fails_separately(self):
        result = self.run_checker("procedure Broken (")
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("probe.adb:", result.stderr)
        self.assertIn("1 with parse errors", result.stdout)


class AdaStyleBaseTests(unittest.TestCase):
    def setUp(self):
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.source = self.repo / "src" / "probe.adb"
        self.source.parent.mkdir()
        self.profile = self.repo / "style.toml"
        write_profile(self.profile)
        self.git("init", "--template=")

    def git(self, *args):
        return subprocess.run(
            ["git", "-c", "user.name=Style Test",
             "-c", "user.email=style-test@example.invalid",
             "-c", "commit.gpgsign=false", *args],
            cwd=self.repo, capture_output=True, check=True, text=True)

    def commit_base(self, source):
        self.source.write_text(source, encoding="utf-8")
        self.git("add", "src/probe.adb")
        self.git("commit", "-m", "Record base")

    def run_checker(self, *args, base="HEAD"):
        command = [sys.executable, CHECKER, "--profile", self.profile]
        if base is not None:
            command.extend(("--base", base))
        return subprocess.run(
            [*command, *args],
            cwd=self.repo, capture_output=True, check=False, text=True)

    def test_new_violation_on_an_unchanged_line(self):
        source = """procedure Probe
is
   procedure Handle (First : Integer
   ); --  Process the supplied values.
begin
   null;
end Probe;
"""
        self.commit_base(source)
        self.source.write_text(
            source.replace("   );", "     ; Second : Integer\n   );"),
            encoding="utf-8")

        diff = self.git("diff", "--unified=0").stdout
        self.assertIn("@@ -3,0 +4 @@", diff)
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:3:22:", result.stdout)
        self.assertIn("formal-layout: 1", result.stdout)

    def test_existing_violation_survives_code_and_comment_edits(self):
        source = """procedure Probe
is
   procedure Handle (First : Integer; Second : Integer);
begin
   null;
end Probe;
"""
        self.commit_base(source)
        edited = source.replace("   procedure Handle", "   --  Handle a pair.\n"
                                "   procedure Handle")
        self.source.write_text(edited.replace("First", "Left"),
                               encoding="utf-8")

        result = self.run_checker(str(self.source))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Checked 1 Ada files", result.stdout)
        self.assertIn("formal-layout: 0", result.stdout)

    def test_new_occurrence_when_another_is_fixed(self):
        source = """procedure Probe
is
   procedure Old is
   begin
      null;
   end Old;
   procedure Newer
   is
   begin
      null;
   end Newer;
begin
   null;
end Probe;
"""
        self.commit_base(source)
        edited = source.replace("Old is", "Old\n   is")
        self.source.write_text(edited.replace("Newer\n   is", "Newer is"),
                               encoding="utf-8")

        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:8:20:", result.stdout)
        self.assertIn("body-is: 1", result.stdout)

    def test_added_compliant_call_does_not_displace_an_existing_finding(self):
        source = """procedure Probe
is
begin
   null;
   Handle (First => 1,
           Second => 2);
end Probe;
"""
        self.commit_base(source)
        self.source.write_text(
            source.replace("   Handle (First", "   Handle\n"
                           "     (First  => 1,\n"
                           "      Second => 2);\n"
                           "   Handle (First"),
            encoding="utf-8")

        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("named-actual-layout: 0", result.stdout)

    def test_renamed_and_added_files(self):
        self.commit_base("procedure Probe is\nbegin\n   null;\nend Probe;\n")
        self.git("mv", "src/probe.adb", "src/renamed probe.adb")
        added = self.source.with_name("added.adb")
        added.write_text("procedure Added is\nbegin\n   null;\nend Added;\n",
                         encoding="utf-8")
        self.git("add", "src/added.adb")

        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Checked 2 Ada files", result.stdout)
        self.assertIn("src/added.adb:1:17:", result.stdout)
        self.assertNotIn("src/renamed probe.adb:", result.stdout)
        self.assertIn("body-is: 1", result.stdout)

    def test_base_requires_sources_in_the_current_directory(self):
        self.commit_base("procedure Probe\nis\nbegin\n   null;\nend Probe;\n")
        empty = self.repo / "empty"
        empty.mkdir()

        result = subprocess.run(
            [sys.executable, CHECKER, "--profile", self.profile,
             "--base", "HEAD"], cwd=empty,
            capture_output=True, check=False, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("no Ada source files selected", result.stderr)

    def test_unchanged_or_deleted_sources_require_no_parse(self):
        self.commit_base("procedure Broken (")

        for delete in (False, True):
            with self.subTest(delete=delete):
                if delete:
                    self.source.unlink()
                result = self.run_checker()
                self.assertEqual(result.returncode, 0,
                                 result.stdout + result.stderr)
                self.assertIn("Checked 0 Ada files", result.stdout)

    def test_base_parse_failure_is_reported(self):
        self.commit_base("procedure Broken (")
        self.source.write_text(
            "procedure Probe\nis\nbegin\n   null;\nend Probe;\n",
            encoding="utf-8")

        result = self.run_checker()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("HEAD:probe.adb:", result.stderr)
        self.assertIn("1 with parse errors", result.stdout)

    def test_contract_comment_on_a_materially_changed_declaration(self):
        source = """procedure Probe
is
   procedure Handle (Value : Integer);
begin
   null;
end Probe;
"""
        self.commit_base(source)
        for edited, expected in (
                (source.replace("Value : Integer", "Value  : integer"), 0),
                (source.replace("Integer", "Positive"), 1)):
            with self.subTest(expected=expected):
                self.source.write_text(edited, encoding="utf-8")
                result = self.run_checker()
                self.assertEqual(result.returncode, expected,
                                 result.stdout + result.stderr)
                self.assertIn(f"contract-comment: {expected}", result.stdout)

    def test_removing_a_contract_comment_reports_unchanged_declaration(self):
        source = """procedure Probe
is
   procedure Handle (Value : Integer);
   --  Process the supplied value.
begin
   null;
end Probe;
"""
        self.commit_base(source)
        edited = source.replace("   --  Process the supplied value.\n", "")
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:3:4:", result.stdout)
        self.assertIn("contract-comment: 1", result.stdout)

    def test_base_cannot_hide_a_removed_contract_behind_a_continuation(self):
        source = """package body Probe is
   procedure Reset; --  Reset the current
   --  state.
   procedure Copy; --  Copy the current state.
end Probe;
"""
        self.commit_base(source)
        edited = source.replace(" --  Copy the current state.", "")
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:4:4:", result.stdout)
        self.assertIn("contract-comment: 1", result.stdout)
        self.assertIn("contract-comment-gap: 0", result.stdout)

    def test_removing_separator_reports_unchanged_body(self):
        self.commit_base(PACKAGE_BODY.format(separator=DIVIDER))
        self.source.write_text(PACKAGE_BODY.format(separator=""),
                               encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:8:4:", result.stdout)
        self.assertIn("subprogram-separator: 1", result.stdout)

    def test_final_newline_compares_file_endings(self):
        source = "procedure Probe\nis\nbegin\n   null;\nend Probe;\n"
        self.commit_base(source)
        self.source.write_text(source.rstrip("\n"), encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("final-newline: 1", result.stdout)

        self.commit_base(source.rstrip("\n"))
        edited = source.replace("   null;", "   null;\n   null;").rstrip("\n")
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("final-newline: 0", result.stdout)

    def test_source_conventions_compared_with_base(self):
        source = """with Ada.Text_IO;
with Ada.Streams;
package body Probe is
   procedure Handle
     (First : Integer;
      Second : Integer)
   is
   begin
      null;
   end Handle;
end Probe;
"""
        self.commit_base(source)
        edited = source.replace("IO;\nwith Ada", "IO; with Ada")
        edited = edited.replace("     (First", "      (First")
        edited = edited.replace("Probe is", "Probe\nis")
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        for rule in ("with-layout", "profile-opening", "package-is"):
            self.assertIn(f"{rule}: 1", result.stdout)

        self.commit_base(edited)
        unrelated = edited.replace("      null;", "      null; --  Keep stub.")
        self.source.write_text(unrelated, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for rule in ("with-layout", "profile-opening", "package-is"):
            self.assertIn(f"{rule}: 0", result.stdout)

    def test_base_uses_the_same_profile_as_the_worktree(self):
        write_profile(self.profile, separator_widths=(70,))
        self.commit_base(PACKAGE_BODY.format(separator="   " + "-" * 70 + "\n"))
        edited = PACKAGE_BODY.format(separator=DIVIDER)
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:9:4:", result.stdout)
        self.assertIn("subprogram-separator: 1", result.stdout)

    def test_profile_selects_tracked_project_directories(self):
        paths = {
            "src/probe.adb", "tools/probe.adb", "tests/probe.adb",
            "parser/probe.adb", "cli/src/probe.adb", "cli/probe.adb",
            "examples/probe.adb",
            "perf/probe.adb", "vendor/probe.adb",
        }
        source = """with Ada.Text_IO, Ada.Streams;
package Probe is
end Probe;
"""
        for name in paths:
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        self.git("add", "--", *sorted(paths))

        write_profile(self.profile, source_dirs=("src", "tests", "cli/src",
                                                 "examples"))
        result = self.run_checker(base=None)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        locations = re.findall(r"^([^:\n]+):1:\d+: ", result.stdout, re.MULTILINE)
        self.assertCountEqual(locations, ("src/probe.adb", "tests/probe.adb",
                                          "cli/src/probe.adb", "examples/probe.adb"))

        result = self.run_checker("vendor/probe.adb", base=None)
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("Checked 1 Ada files", result.stdout)
        self.assertIn("vendor/probe.adb:1:", result.stdout)

    def test_profile_can_be_loaded_from_a_project_file(self):
        write_profile(self.profile, rules=("final-newline",))
        self.commit_base("procedure Probe is\nbegin\n   null;\nend Probe;\n")
        self.source.write_text("procedure Probe is\nbegin\n   null;\nend Probe;",
                               encoding="utf-8")

        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("final-newline: 1", result.stdout)
        self.assertNotIn("body-is:", result.stdout)

        result = subprocess.run(
            [sys.executable, CHECKER, "--base", "HEAD"], cwd=self.repo,
            capture_output=True, check=False, text=True)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("--profile", result.stderr)

        self.profile.unlink()
        result = self.run_checker()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("style.toml", result.stderr)

        valid = 'source_dirs = ["src"]\nrules = ["final-newline"]\n'
        for contents, error in (
                (valid + "unknown_key = true\n", "unknown profile keys: unknown_key"),
                (valid.replace('"final-newline"', ""), "at least one rule"),
                (valid.replace("final-newline", "missing-rule"), "missing-rule")):
            with self.subTest(contents=contents):
                self.profile.write_text(contents, encoding="utf-8")
                result = self.run_checker()
                self.assertEqual(result.returncode, 2,
                                 result.stdout + result.stderr)
                self.assertIn(error, result.stderr)

    def test_each_source_directory_requires_a_tracked_ada_file(self):
        source = "procedure Probe\nis\nbegin\n   null;\nend Probe;\n"
        self.commit_base(source)
        write_profile(self.profile, source_dirs=("src", "mistyped"))

        for base in (None, "HEAD"):
            with self.subTest(base=base):
                result = self.run_checker(base=base)
                self.assertEqual(result.returncode, 2,
                                 result.stdout + result.stderr)
                self.assertIn("source_dirs: mistyped", result.stderr)

        result = self.run_checker("src/probe.adb", base=None)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Checked 1 Ada files", result.stdout)

    def test_base_reports_new_whitespace_only_arrow_misalignment(self):
        source = """package body Probe is
   Items : constant array (1 .. 2) of Integer :=
     (1 => 1,
      2 => 2);
end Probe;
"""
        self.commit_base(source)
        write_profile(self.profile, rules=("arrow-alignment",))
        self.source.write_text(source.replace("2 =>", "2  =>"),
                               encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:4:10:", result.stdout)
        self.assertIn("arrow-alignment: 1", result.stdout)

    def test_base_reports_new_whitespace_only_object_colon_misalignment(self):
        source = """package body Probe is
   First  : Integer;
   Second : Boolean;
end Probe;
"""
        self.commit_base(source)
        write_profile(self.profile, rules=("colon-alignment",))
        self.source.write_text(source.replace("Second :", "Second  :"),
                               encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:3:12:", result.stdout)
        self.assertIn("colon-alignment: 1", result.stdout)

    def test_base_reports_new_control_block_gap_in_show_phase(self):
        source = """procedure Show_Phase
is
begin
   case Event is
      when Updated =>
         if not Verbose_Display then
            return;
         end if;
         if not Terminal_Active then
            Terminal_Active := True;
            UI.Hide_Cursor;
         end if;
         Clear_Worker_Frame;
         for I in Items'Range loop
            declare
               Line : constant String := UI.Format_Worker_Status (Items (I));
            begin
               Ada.Text_IO.Put_Line (Line);
            end;
         end loop;
         Ada.Text_IO.Put (Label);
      when others =>
         null;
   end case;
end Show_Phase;
"""
        write_profile(self.profile,
                      rules=("control-block-gap", "declare-block-gap"))
        separated = source.replace("         if not Terminal_Active",
                                   "\n         if not Terminal_Active")
        self.commit_base(separated)
        self.source.write_text(source, encoding="utf-8")

        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:9:10:", result.stdout)
        self.assertIn("control-block-gap: 1", result.stdout)
        self.assertIn("declare-block-gap: 0", result.stdout)

        result = self.run_checker(base=None)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("control-block-gap", result.stdout)
        self.assertNotIn("declare-block-gap", result.stdout)

        self.commit_base(source)
        edited = source.replace("UI.Hide_Cursor;", "UI.Hide_Cursor; --  Redraw.")
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Checked 1 Ada files", result.stdout)
        self.assertIn("control-block-gap: 0", result.stdout)

    def test_base_reports_new_declare_gap_in_clean_packages(self):
        source = """procedure Clean_Packages
is
begin
   if Workers > Active_Workers then
      Processes.Restart (Manager_Count => Workers);
   end if;
   Checkouts.Cleanup.Run;
   Finish_Check_Line;
   for Item of Packages.Results loop
      Counts (Item.State) := Counts (Item.State) + 1;
      if Item.State = Checkouts.Failed then
         Print_Failure (Item);
      end if;
   end loop;
   declare
      Summary : constant String := "Package cleanup";
   begin
      Ada.Text_IO.Put_Line (Summary);
   end;
end Clean_Packages;
"""
        write_profile(self.profile,
                      rules=("control-block-gap", "declare-block-gap"))
        separated = source.replace("   declare\n", "\n   declare\n")
        self.commit_base(separated)
        self.source.write_text(source, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:15:4:", result.stdout)
        self.assertIn("control-block-gap: 0", result.stdout)
        self.assertIn("declare-block-gap: 1", result.stdout)

        self.commit_base(source)
        edited = source.replace('"Package cleanup"', '"Cleanup summary"')
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("declare-block-gap: 0", result.stdout)

        commented = source.replace("   declare\n",
                                   "   --  Print the summary.\n   declare\n")
        self.source.write_text(commented, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_guard_sequence_stays_together(self):
        self.commit_base("procedure Probe\nis\nbegin\n   null;\nend Probe;\n")
        write_profile(self.profile, rules=("control-block-gap",))
        source = """procedure Probe
is
begin
   if Skip then
      return;
   end if;
   if Invalid then
      raise Constraint_Error;
   end if;
   --  Process the requested work.
   while Pending loop
      Process;
   end loop;
end Probe;
"""
        self.source.write_text(source, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("control-block-gap: 0", result.stdout)

        edited = source.replace("      return;\n",
                                "      return;\n   else\n      Prepare;\n")
        self.source.write_text(edited, encoding="utf-8")
        result = self.run_checker()
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("src/probe.adb:9:4:", result.stdout)
        self.assertIn("control-block-gap: 1", result.stdout)


if __name__ == "__main__":
    unittest.main()
