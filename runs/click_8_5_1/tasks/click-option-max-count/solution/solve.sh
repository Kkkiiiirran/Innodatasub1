#!/bin/bash
set -euo pipefail

cd /app
cat <<'__CLICK_TASK_FACTORY_PATCH_EOF__' > /tmp/reference.diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..b2beb37 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -2975,6 +2975,7 @@ class Option(Parameter):
     default: t.Any | t.Callable[[], t.Any] | None
 
     count: bool
+    max_count: int | None
     allow_from_autoenv: bool
     show_default: bool | str | None
     show_choices: bool
@@ -2999,6 +3000,7 @@ class Option(Parameter):
         show_choices: bool = True,
         show_envvar: bool = False,
         deprecated: bool | str = False,
+        max_count: int | None = None,
         **attrs: t.Any,
     ) -> None:
         super().__init__(
@@ -3046,7 +3048,26 @@ class Option(Parameter):
         # without reintroducing parallel "was it explicit?" tracking.
         self.flag_value = flag_value
         self.count = count
-        if count and self.default is UNSET:
+
+        if max_count is not None:
+            if max_count < 1:
+                raise ValueError(f"max_count must be >= 1, got {max_count}")
+
+            if not multiple and not count:
+                multiple = True
+                self.multiple = True
+
+            if count:
+                count = False
+                self.count = False
+                multiple = True
+                self.multiple = True
+
+            self.nargs = 1
+
+        self.max_count = max_count
+
+        if self.count and self.default is UNSET:
             self.default = 0
 
         self.allow_from_autoenv = allow_from_autoenv
@@ -3217,6 +3238,9 @@ class Option(Parameter):
             count=self.count,
             hidden=self.hidden,
         )
+
+        if self.max_count is not None:
+            info_dict["max_count"] = self.max_count
         return info_dict
 
     def get_default(
@@ -3692,7 +3716,16 @@ class Option(Parameter):
             return value
 
         # in the normal case, rely on Parameter.process_value
-        return super().process_value(ctx, value)
+        value = super().process_value(ctx, value)
+
+        if self.max_count is not None and isinstance(value, (list, tuple)):
+            if len(value) > self.max_count:
+                raise UsageError(
+                    f"Option '{self.name}' may be specified at most {self.max_count} time(s), "
+                    f"but was specified {len(value)} time(s)."
+                )
+
+        return value
 
 
 class Argument(Parameter):
__CLICK_TASK_FACTORY_PATCH_EOF__
git apply --whitespace=nowarn /tmp/reference.diff
rm -f /tmp/reference.diff
