#!/bin/bash
set -euo pipefail

cd /app
cat <<'__CLICK_TASK_FACTORY_PATCH_EOF__' > /tmp/reference.diff
diff --git a/src/click/__init__.py b/src/click/__init__.py
index a34ab02..908a423 100644
--- a/src/click/__init__.py
+++ b/src/click/__init__.py
@@ -67,6 +67,8 @@ from .types import STRING as STRING
 from .types import Tuple as Tuple
 from .types import UNPROCESSED as UNPROCESSED
 from .types import UUID as UUID
+from .types import PortRange as PortRange
+from .types import PORT_RANGE as PORT_RANGE
 from .utils import echo as echo
 from .utils import format_filename as format_filename
 from .utils import get_app_dir as get_app_dir
diff --git a/src/click/types.py b/src/click/types.py
index b6e98a9..713f887 100644
--- a/src/click/types.py
+++ b/src/click/types.py
@@ -1420,6 +1420,95 @@ INT: t.Final[IntParamType] = IntParamType()
 
 #: A floating point value parameter.  This can also be selected by using
 #: ``float`` as type.
+class PortRange(ParamType[int]):
+    """Validate and convert TCP/UDP port numbers.
+
+    The default range is 1-65535 inclusive. ``min_open`` and ``max_open``
+    make the lower or upper bound exclusive, respectively. If ``clamp``
+    is ``True`` values outside the effective range are clamped to the nearest
+    bound instead of raising an error.
+    """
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
+    def _effective_min(self) -> int:
+        return self.min_port + (1 if self.min_open else 0)
+
+    def _effective_max(self) -> int:
+        return self.max_port - (1 if self.max_open else 0)
+
+    def convert(
+        self,
+        value: t.Any,
+        param: t.Optional["Parameter"],
+        ctx: t.Optional[Context],
+    ) -> int:
+        # Reject booleans explicitly – they are subclasses of int.
+        if isinstance(value, bool):
+            self.fail(f"Invalid port number: {value}", param, ctx)
+
+        # Try to coerce to an integer.
+        try:
+            if isinstance(value, int):
+                port = value
+            elif isinstance(value, float):
+                if value.is_integer():
+                    port = int(value)
+                else:
+                    raise ValueError
+            else:
+                # Handles strings and other objects that can be cast to int.
+                port = int(str(value))
+        except Exception:
+            self.fail(f"Invalid port number: {value}", param, ctx)
+
+        eff_min = self._effective_min()
+        eff_max = self._effective_max()
+
+        if self.clamp:
+            if port < eff_min:
+                return eff_min
+            if port > eff_max:
+                return eff_max
+            return port
+
+        if not (eff_min <= port <= eff_max):
+            self.fail(f"Port must be between {eff_min} and {eff_max}", param, ctx)
+        return port
+
+    def get_metavar(
+        self,
+        param: t.Optional["Parameter"],
+        ctx: t.Optional[Context],
+    ) -> str:
+        if (
+            self.min_port == 1
+            and self.max_port == 65535
+            and not self.min_open
+            and not self.max_open
+        ):
+            return "PORT"
+        return f"PORT[{self.min_port}-{self.max_port}]"
+
+    def __repr__(self) -> str:
+        return f"<PortRange {self.min_port}-{self.max_port}>"
+
+# Module‑level singleton with default parameters.
+PORT_RANGE: PortRange = PortRange()
 FLOAT: t.Final[FloatParamType] = FloatParamType()
 
 #: A boolean parameter.  This is the default for boolean flags.  This can
__CLICK_TASK_FACTORY_PATCH_EOF__
git apply --whitespace=nowarn /tmp/reference.diff
rm -f /tmp/reference.diff
