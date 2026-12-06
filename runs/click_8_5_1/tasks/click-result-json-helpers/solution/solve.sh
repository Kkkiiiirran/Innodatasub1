#!/bin/bash
set -euo pipefail

cd /app
cat <<'__CLICK_TASK_FACTORY_PATCH_EOF__' > /tmp/reference.diff
diff --git a/src/click/testing.py b/src/click/testing.py
index 58696e9..bb12bc1 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -313,6 +313,38 @@ class Result:
         exc_str = repr(self.exception) if self.exception else "okay"
         return f"<{type(self).__name__} {exc_str}>"
 
+    def json(self, encoding: str | None = None) -> t.Any:
+        """Decode the captured stdout as JSON.
+
+        :param encoding: The encoding to use. Defaults to the runner's charset.
+        :raises click.BadParameter: If the output is empty or invalid JSON.
+        """
+        import json
+        from .exceptions import BadParameter
+
+        if not self.stdout_bytes:
+            raise BadParameter("JSON data is missing.")
+
+        if encoding is None:
+            encoding = self.runner.charset
+
+        try:
+            data = self.stdout_bytes.decode(encoding)
+            return json.loads(data)
+        except json.JSONDecodeError as e:
+            raise BadParameter(str(e)) from e
+
+    def assert_json_equal(self, expected: t.Any, encoding: str | None = None) -> None:
+        """Assert that the captured stdout matches the expected JSON object.
+
+        :param expected: The expected Python object to compare against.
+        :param encoding: The encoding to use for decoding stdout.
+        """
+        actual = self.json(encoding=encoding)
+
+        if actual != expected:
+            raise AssertionError(f"Actual: {actual!r}, Expected: {expected!r}")
+
 
 class CliRunner:
     """The CLI runner provides functionality to invoke a Click command line
__CLICK_TASK_FACTORY_PATCH_EOF__
git apply --whitespace=nowarn /tmp/reference.diff
rm -f /tmp/reference.diff
