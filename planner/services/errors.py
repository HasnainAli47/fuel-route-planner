class PlanError(Exception):
    """A problem the API caller should see. `status` is the HTTP code to return."""

    def __init__(self, message, status=422):
        super().__init__(message)
        self.status = status
