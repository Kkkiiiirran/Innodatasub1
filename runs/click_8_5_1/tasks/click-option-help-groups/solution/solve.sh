#!/bin/bash
set -euo pipefail

cd /app
cat <<'__CLICK_TASK_FACTORY_PATCH_EOF__' > /tmp/reference.diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..fc0a810 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1295,15 +1295,27 @@ class Command:
 
     def format_options(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all the options into the formatter if they exist."""
-        opts = []
+        groups: dict[str, list[tuple[str, str]]] = {}
+        group_order: list[str] = []
+        default_group = _("Options")
+
         for param in self.get_params(ctx):
+            if isinstance(param, Argument):
+                continue
+
             rv = param.get_help_record(ctx)
-            if rv is not None and not isinstance(param, Argument):
-                opts.append(rv)
+            if rv is not None:
+                help_group = getattr(param, "help_group", None) or default_group
+
+                if help_group not in groups:
+                    groups[help_group] = []
+                    group_order.append(help_group)
 
-        if opts:
-            with formatter.section(_("Options")):
-                formatter.write_dl(opts)
+                groups[help_group].append(rv)
+
+        for name in group_order:
+            if groups[name]:
+                formatter.write_option_group(name, groups[name])
 
     def format_arguments(self, ctx: Context, formatter: HelpFormatter) -> None:
         """Writes all arguments into the formatter, if at least one is documented.
@@ -2999,8 +3011,12 @@ class Option(Parameter):
         show_choices: bool = True,
         show_envvar: bool = False,
         deprecated: bool | str = False,
+        help_group: str | None = None,
         **attrs: t.Any,
     ) -> None:
+        if help_group is not None and not isinstance(help_group, str):
+            raise TypeError(f"help_group must be a string or None, got {help_group.__class__.__name__}")
+
         super().__init__(
             param_decls,
             type=type,
@@ -3009,6 +3025,7 @@ class Option(Parameter):
             help=help,
             **attrs,
         )
+        self.help_group = help_group
 
         # Phase 1: prompt-related attributes. ``_infer_flag_kind`` reads ``self.prompt``
         # and ``self.prompt_required`` so this must run first.
diff --git a/src/click/formatting.py b/src/click/formatting.py
index c4aa2de..439faac 100644
--- a/src/click/formatting.py
+++ b/src/click/formatting.py
@@ -204,6 +204,12 @@ class HelpFormatter:
     def write_heading(self, heading: str) -> None:
         """Writes a heading into the buffer."""
         self.write(f"{'':>{self.current_indent}}{heading}:\n")
+    def write_option_group(self, heading: str, rows: list[tuple[str, str]]) -> None:
+        """Write a heading and a definition list for a group of options.
+        Used internally by ``Command.format_options`` when options have ``help_group`` set.
+        """
+        with self.section(heading):
+            self.write_dl(rows)
 
     def write_paragraph(self) -> None:
         """Writes a paragraph into the buffer."""
__CLICK_TASK_FACTORY_PATCH_EOF__
git apply --whitespace=nowarn /tmp/reference.diff
rm -f /tmp/reference.diff
