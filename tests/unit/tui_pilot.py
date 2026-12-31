"""A Textual pilot that waits for the screen, as a person does: on a busy machine a dialog takes a moment to draw."""

TRIES, WAIT_S = 200, 0.05


class PatientPilot:
    """`press` lets the screen settle; `click` waits until its target is there."""

    def __init__(self, app, pilot):
        self.app, self.pilot = app, pilot

    async def pause(self, delay=None):
        """Lets the app work."""
        await self.pilot.pause(delay)

    async def press(self, *keys):
        """One key after another, each answered before the next."""
        for key in keys:
            await self.pilot.press(key)
            await self.pilot.pause(WAIT_S)

    async def click(self, selector):
        """A click on the widget, once it is drawn."""
        for _ in range(TRIES):
            if any(widget.region.area for widget in self.app.screen.query(selector)):
                break
            await self.pilot.pause(WAIT_S)
        await self.pilot.click(selector)
        await self.pilot.pause(WAIT_S)
