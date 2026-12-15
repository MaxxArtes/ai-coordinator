class MCPServer:
    def __init__(self, name, version=None, instructions=None):
        self.name, self.version, self.instructions, self.tools = name, version, instructions, {}

    def tool(self, meta=None, **_):
        def deco(fn):
            self.tools[fn.__name__] = fn
            return fn
        return deco

    def run(self):
        raise RuntimeError("stub server does not run")
