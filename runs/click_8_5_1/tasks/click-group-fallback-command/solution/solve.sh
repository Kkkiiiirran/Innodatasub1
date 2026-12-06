#!/bin/bash
set -euo pipefail

cd /app
cat <<'__CLICK_TASK_FACTORY_PATCH_EOF__' > /tmp/reference.diff
diff --git a/src/click/core.py b/src/click/core.py
index e4b6b57..ca82bb6 100644
--- a/src/click/core.py
+++ b/src/click/core.py
@@ -1726,6 +1726,7 @@ class Group(Command):
     subcommand_metavar: str
     chain: bool
     _result_callback: t.Callable[..., t.Any] | None
+    fallback_command: str | None
 
     def __init__(
         self,
@@ -1738,6 +1739,7 @@ class Group(Command):
         subcommand_metavar: str | None = None,
         chain: bool = False,
         result_callback: t.Callable[..., t.Any] | None = None,
+        fallback_command: str | None = None,
         **kwargs: t.Any,
     ) -> None:
         super().__init__(name, **kwargs)
@@ -1774,6 +1776,9 @@ class Group(Command):
         # The result callback that is stored. This can be set or
         # overridden with the :func:`result_callback` decorator.
         self._result_callback = result_callback
+        #: The name of the fallback command to invoke if an unknown
+        #: subcommand is provided.
+        self.fallback_command = fallback_command
 
         if self.chain:
             for param in self.params:
@@ -1799,6 +1804,13 @@ class Group(Command):
 
         info_dict.update(commands=commands, chain=self.chain)
         return info_dict
+    def set_fallback(self, command_name: str) -> None:
+        """Sets the fallback command by name. The command must already
+        be registered in the group.
+
+        .. versionadded:: 8.2
+        """
+        self.fallback_command = command_name
 
     def add_command(self, cmd: Command, name: str | None = None) -> None:
         """Registers another :class:`Command` with this group.  If the name
@@ -2106,9 +2118,32 @@ class Group(Command):
         # resolve things like --help which now should go to the main
         # place.
         if cmd is None and not ctx.resilient_parsing:
+            if self.fallback_command is not None:
+                if cmd_name == self.fallback_command:
+                    raise UsageError(
+                        _("Recursive fallback detected for command {name!r}.").format(
+                            name=cmd_name
+                        ),
+                        ctx=ctx,
+                    )
+
+                fallback = self.get_command(ctx, self.fallback_command)
+
+                if fallback is None:
+                    raise BadParameter(
+                        _("Fallback command {name!r} not found.").format(
+                            name=self.fallback_command
+                        ),
+                        ctx=ctx,
+                    )
+
+                return self.fallback_command, fallback, args
+
             if _split_opt(cmd_name)[0]:
                 self.parse_args(ctx, args)
+
             raise NoSuchCommand(cmd_name, possibilities=self.commands, ctx=ctx)
+
         return cmd_name if cmd else None, cmd, args[1:]
 
     def shell_complete(self, ctx: Context, incomplete: str) -> list[CompletionItem]:
__CLICK_TASK_FACTORY_PATCH_EOF__
git apply --whitespace=nowarn /tmp/reference.diff
rm -f /tmp/reference.diff
