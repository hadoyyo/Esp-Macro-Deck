class UserError(Exception):
    def __init__(self, code: str, **params):
        super().__init__(f"{code} {params}" if params else code)
        self.code, self.params = code, params
