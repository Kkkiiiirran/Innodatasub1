#!/bin/bash
set -euo pipefail

cd /app
cat <<'__CLICK_TASK_FACTORY_PATCH_EOF__' > /tmp/reference.diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..fd0eca5 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -68,6 +68,8 @@ from .types import Tuple as Tuple
 from .types import UNPROCESSED as UNPROCESSED
 from .types import UUID as UUID
 from .utils import echo as echo
+from .types import PortRange as PortRange
+from .types import PORT_RANGE as PORT_RANGE
 from .utils import format_filename as format_filename
 from .utils import get_app_dir as get_app_dir
 from .utils import open_file as open_file
diff --git a/src/click/types.py b/src/click/types.py
index b6e98a9..5a1cad3 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -1426,6 +1426,87 @@ FLOAT: t.Final[FloatParamType] = FloatParamType()
 #: also be selected by using ``bool`` as a type.
 BOOL: t.Final[BoolParamType] = BoolParamType()
 
+class PortRange(ParamType[int]):
+    """Validate TCP/UDP port numbers."""
+
+    name = "port"
+
+    def __init__(
+        self,
+        min_port: int = 1,
+        max_port: int = 65535,
+        min_open: bool = False,
+        max_open: bool = False,
+        clamp: bool = False,
+    ) -> None:
+        self.min_port = min_port
+        self.max_port = max_port
+        self.min_open = min_open
+        self.max_open = max_open
+        self.clamp = clamp
+
+    def _effective_bounds(self) -> tuple[int, int]:
+        effective_min = self.min_port + (1 if self.min_open else 0)
+        effective_max = self.max_port - (1 if self.max_open else 0)
+        return effective_min, effective_max
+
+    def convert(self, value: t.Any, param: "Parameter | None", ctx: "Context | None") -> int | None:
+        if value is None:
+            return None
+
+        # Reject booleans explicitly
+        if isinstance(value, bool):
+            raise BadParameter("Invalid port number")
+
+        # Convert from string
+        if isinstance(value, str):
+            try:
+                value_int = int(value, 0)
+            except Exception:
+                raise BadParameter("Invalid port number")
+        elif isinstance(value, int):
+            value_int = value
+        elif isinstance(value, float):
+            if not value.is_integer():
+                raise BadParameter("Invalid port number")
+            value_int = int(value)
+        else:
+            try:
+                value_int = int(value)  # type: ignore[arg-type]
+            except Exception:
+                raise BadParameter("Invalid port number")
+
+        effective_min, effective_max = self._effective_bounds()
+
+        if self.clamp:
+            if value_int < effective_min:
+                return effective_min
+            if value_int > effective_max:
+                return effective_max
+            return value_int
+
+        if not (effective_min <= value_int <= effective_max):
+            raise BadParameter(f"Port must be between {effective_min} and {effective_max}")
+
+        return value_int
+
+    def get_metavar(self, param: "Parameter | None", ctx: "Context | None") -> str:
+        effective_min, effective_max = self._effective_bounds()
+        if (
+            self.min_port == 1
+            and self.max_port == 65535
+            and not self.min_open
+            and not self.max_open
+        ):
+            return "PORT"
+        return f"PORT[{effective_min}-{effective_max}]"
+
+    def __repr__(self) -> str:
+        effective_min, effective_max = self._effective_bounds()
+        return f"<PortRange {effective_min}-{effective_max}>"
+
+# Default instance
+PORT_RANGE: PortRange = PortRange()
 #: A UUID parameter.
 UUID: t.Final[UUIDParameterType] = UUIDParameterType()
 
__CLICK_TASK_FACTORY_PATCH_EOF__
git apply --whitespace=nowarn /tmp/reference.diff
rm -f /tmp/reference.diff
