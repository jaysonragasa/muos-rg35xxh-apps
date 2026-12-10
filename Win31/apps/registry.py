#!/usr/bin/env python3
"""Open/Closed Windows 3.1 Application Registry."""


class Win31AppRegistry:
    _entries: list[tuple[str, type]] = []

    @classmethod
    def register(cls, *aliases: str):
        def _dec(app_cls):
            for a in aliases:
                cls._entries.append((a, app_cls))
            return app_cls
        return _dec

    @classmethod
    def bind_to_kernel(cls, kernel):
        for alias, app_cls in cls._entries:
            kernel.register_app(alias, app_cls)


def register_all_apps(kernel):
    Win31AppRegistry.bind_to_kernel(kernel)
