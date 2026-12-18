class ProviderError(Exception):
    """A routing, weather or place service couldn't answer. The message is shown to the user.

    `code` tells the page what kind of problem it is: "busy" (try again soon), "no_route"
    (no road links the places) or "forecast_range" (the trip runs past the forecast).
    """

    def __init__(self, message, code="busy"):
        super().__init__(message)
        self.code = code
