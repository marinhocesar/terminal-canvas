#!/usr/bin/env python3
# flake8: noqa 501
import curses
import sys
import time
from enum import Enum


class Mode(Enum):
    NORMAL = "NORMAL"
    INSERT = "INSERT"
    LINE = "LINE"
    THIN_LINE = "THIN_LINE"  # New mode for 1-char width lines
    RECTANGLE = "RECTANGLE"
    COMMAND = "COMMAND"
    ERASE = "ERASE"


class DiagramEditor:
    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.mode = Mode.NORMAL
        self.cursor_y = 0
        self.cursor_x = 0

        # Initialize viewport position (top-left corner of view)
        self.viewport_y = 0
        self.viewport_x = 0

        # Initial canvas size (same as console)
        self.init_height = curses.LINES - 1
        self.init_width = curses.COLS - 1

        # Create expandable canvas (start with console size)
        self.canvas = [
            [" " for _ in range(self.init_width)] for _ in range(self.init_height)
        ]

        # Track actual canvas dimensions
        self.canvas_height = self.init_height
        self.canvas_width = self.init_width

        self.command_buffer = ""
        self.drawing_start: tuple[int, int] | None = None
        self.status_message = ""
        self.modified = False
        self.last_saved_state = None
        self.update_saved_state()
        self.current_file = None  # Track the current file name

        # Setup colors
        curses.start_color()
        curses.init_pair(1, curses.COLOR_WHITE, curses.COLOR_BLACK)
        curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_WHITE)
        curses.init_pair(3, curses.COLOR_YELLOW, curses.COLOR_BLACK)
        curses.init_pair(4, curses.COLOR_RED, curses.COLOR_BLACK)

        # Hide cursor
        curses.curs_set(1)

        # Enable keypad input
        self.stdscr.keypad(True)

        self.preview_char = None

        # Add undo/redo stacks
        self.undo_stack = []
        self.redo_stack = []
        self.max_history = 100  # Maximum number of undo states to keep

        self.command_sequence = ""  # For handling multi-char commands like 'gg'
        self.command_timeout = 0.5  # Seconds to wait for complete command
        self.last_command_time = 0  # Track when last command char was pressed

    def find_next_char_in_direction(
        self, direction: str, start_y: int, start_x: int
    ) -> tuple[int, int]:
        """Find the next non-space character or empty space after a character in the specified direction."""
        current_is_space = self.canvas[start_y][start_x] == " "

        if direction == "left":
            # Search left
            for x in range(start_x - 1, -1, -1):
                if current_is_space:
                    # Looking for next character
                    if self.canvas[start_y][x] != " ":
                        return start_y, x
                else:
                    # Looking for empty space after a character
                    if self.canvas[start_y][x] == " " and (
                        x == 0 or self.canvas[start_y][x - 1] != " "
                    ):
                        return start_y, x
            return start_y, 0

        elif direction == "right":
            # Search right
            for x in range(start_x + 1, self.canvas_width):
                if current_is_space:
                    # Looking for next character
                    if self.canvas[start_y][x] != " ":
                        return start_y, x
                else:
                    # Looking for empty space after a character
                    if self.canvas[start_y][x] == " " and (
                        x == self.canvas_width - 1 or self.canvas[start_y][x + 1] != " "
                    ):
                        return start_y, x
            return start_y, self.canvas_width - 1

        elif direction == "up":
            # Search up
            for y in range(start_y - 1, -1, -1):
                if current_is_space:
                    # Looking for next character
                    if self.canvas[y][start_x] != " ":
                        return y, start_x
                else:
                    # Looking for empty space after a character
                    if self.canvas[y][start_x] == " " and (
                        y == 0 or self.canvas[y - 1][start_x] != " "
                    ):
                        return y, start_x
            return 0, start_x

        else:  # down
            # Search down
            for y in range(start_y + 1, self.canvas_height):
                if current_is_space:
                    # Looking for next character
                    if self.canvas[y][start_x] != " ":
                        return y, start_x
                else:
                    # Looking for empty space after a character
                    if self.canvas[y][start_x] == " " and (
                        y == self.canvas_height - 1
                        or self.canvas[y + 1][start_x] != " "
                    ):
                        return y, start_x
            return self.canvas_height - 1, start_x

    def get_preview_char(self) -> str | None:
        """Get the preview character that would be drawn at current position."""
        if self.mode == Mode.LINE and self.drawing_start:
            y1, x1 = self.drawing_start
            y2, x2 = self.cursor_y, self.cursor_x

            if x1 == x2:  # Vertical line
                return "│"
            elif y1 == y2:  # Horizontal line
                return "─"
            else:  # Diagonal line
                if (y2 - y1) * (1 if x2 > x1 else -1) * (1 if y2 > y1 else -1) > 0:
                    return "╲"
                else:
                    return "╱"

        elif self.mode == Mode.RECTANGLE and self.drawing_start:
            y1, x1 = self.drawing_start
            y2, x2 = self.cursor_y, self.cursor_x

            # Determine which corner we're at
            if y2 == y1:  # Top or bottom edge
                return "─"
            elif x2 == x1:  # Left or right edge
                return "│"
            elif y2 < y1 and x2 < x1:  # Top-left corner
                return "┌"
            elif y2 < y1 and x2 > x1:  # Top-right corner
                return "┐"
            elif y2 > y1 and x2 < x1:  # Bottom-left corner
                return "└"
            else:  # Bottom-right corner
                return "┘"

        return None

    def get_diagonal_char(self, dx: int, dy: int, is_forward_slash: bool) -> str:
        """Get the appropriate diagonal character based on slope."""
        # Calculate slope ratio to determine which character to use
        slope = dy / dx if dx != 0 else float("inf")
        slope = abs(slope)

        if is_forward_slash:  # Forward slash (/)
            if slope < 0.2:  # Very shallow (almost horizontal)
                return "─"
            elif slope > 5:  # Very steep (almost vertical)
                return "│"
            elif slope < 0.5:
                return "∕"  # Somewhat shallow
            elif slope > 2:
                return "⟋"  # Somewhat steep
            else:
                return "╱"  # Medium slope
        else:  # Back slash (\)
            if slope < 0.2:  # Very shallow (almost horizontal)
                return "─"
            elif slope > 5:  # Very steep (almost vertical)
                return "│"
            elif slope < 0.5:
                return "∖"  # Somewhat shallow
            elif slope > 2:
                return "⟍"  # Somewhat steep
            else:
                return "╲"  # Medium slope

    def get_preview_line(
        self, y1: int, x1: int, y2: int, x2: int
    ) -> list[tuple[int, int, str]]:
        """Get list of preview characters for a line from (y1,x1) to (y2,x2)."""
        preview = []

        if x1 == x2:  # Vertical line
            for y in range(min(y1, y2), max(y1, y2) + 1):
                preview.append((y, x1, "│" if self.mode != Mode.ERASE else " "))
        elif y1 == y2:  # Horizontal line
            for x in range(min(x1, x2), max(x1, x2) + 1):
                preview.append((y1, x, "─" if self.mode != Mode.ERASE else " "))
        else:  # Diagonal line
            dx = abs(x2 - x1)
            dy = abs(y2 - y1)
            x, y = x1, y1

            # Determine slope direction
            sx = 1 if x2 > x1 else -1
            sy = 1 if y2 > y1 else -1

            # Choose diagonal character based on slope direction and angle
            is_forward_slash = not ((x2 > x1 and y2 > y1) or (x2 < x1 and y2 < y1))
            char = self.get_diagonal_char(dx, dy, is_forward_slash)

            if self.mode == Mode.ERASE:
                char = " "

            if dx > dy:
                err = dx / 2
                while x != x2:
                    preview.append((y, x, char))
                    err -= dy
                    if err < 0:
                        y += sy
                        err += dx
                    x += sx
            else:
                err = dy / 2
                while y != y2:
                    preview.append((y, x, char))
                    err -= dx
                    if err < 0:
                        x += sx
                        err += dy
                    y += sy
            preview.append((y2, x2, char))

        return preview

    def get_preview_rectangle(
        self, y1: int, x1: int, y2: int, x2: int
    ) -> list[tuple[int, int, str]]:
        """Get list of preview characters for a rectangle from (y1,x1) to (y2,x2)."""
        preview = []
        min_y, max_y = min(y1, y2), max(y1, y2)
        min_x, max_x = min(x1, x2), max(x1, x2)

        # Draw horizontal lines
        for x in range(min_x, max_x + 1):
            preview.append((min_y, x, "─"))  # Top edge
            preview.append((max_y, x, "─"))  # Bottom edge

        # Draw vertical lines
        for y in range(min_y, max_y + 1):
            preview.append((y, min_x, "│"))  # Left edge
            preview.append((y, max_x, "│"))  # Right edge

        # Draw corners
        preview.append((min_y, min_x, "┌"))  # Top-left
        preview.append((min_y, max_x, "┐"))  # Top-right
        preview.append((max_y, min_x, "└"))  # Bottom-left
        preview.append((max_y, max_x, "┘"))  # Bottom-right

        return preview

    def get_preview_erase(
        self, y1: int, x1: int, y2: int, x2: int
    ) -> list[tuple[int, int, str]]:
        """Get list of preview spaces for erasing a rectangle area."""
        preview = []
        min_y, max_y = min(y1, y2), max(y1, y2)
        min_x, max_x = min(x1, x2), max(x1, x2)

        # Draw dotted borders
        for x in range(min_x, max_x + 1):
            # Top and bottom edges with alternating dots
            if (x - min_x) % 2 == 0:
                preview.append((min_y, x, "·"))
                preview.append((max_y, x, "·"))

        for y in range(min_y + 1, max_y):
            # Left and right edges with alternating dots
            if (y - min_y) % 2 == 0:
                preview.append((y, min_x, "·"))
                preview.append((y, max_x, "·"))

        # Add corners with special characters
        preview.append((min_y, min_x, "╭"))
        preview.append((min_y, max_x, "╮"))
        preview.append((max_y, min_x, "╰"))
        preview.append((max_y, max_x, "╯"))

        return preview

    def get_preview_thin_line(
        self, y1: int, x1: int, y2: int, x2: int
    ) -> list[tuple[int, int, str]]:
        """Get list of preview characters for a thin line from (y1,x1) to (y2,x2)."""
        preview = []
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        x, y = x1, y1
        sx = 1 if x2 > x1 else -1
        sy = 1 if y2 > y1 else -1

        # Collect points using Bresenham's algorithm
        points = []
        if dx > dy:
            err = dx / 2
            while x != x2:
                points.append((y, x))
                err -= dy
                if err < 0:
                    y += sy
                    err += dx
                x += sx
        else:
            err = dy / 2
            while y != y2:
                points.append((y, x))
                err -= dx
                if err < 0:
                    x += sx
                    err += dy
                y += sy
        points.append((y2, x2))

        # Generate preview characters
        for i, (y, x) in enumerate(points):
            if i == 0:  # First point
                next_y, next_x = points[1] if len(points) > 1 else (y2, x2)
                char = self.get_thin_line_char(None, (next_y - y, next_x - x))
            elif i == len(points) - 1:  # Last point
                prev_y, prev_x = points[i - 1]
                char = self.get_thin_line_char((y - prev_y, x - prev_x), None)
            else:  # Middle points
                prev_y, prev_x = points[i - 1]
                next_y, next_x = points[i + 1]
                char = self.get_thin_line_char(
                    (y - prev_y, x - prev_x), (next_y - y, next_x - x)
                )
            preview.append((y, x, char))

        return preview

    def update_saved_state(self):
        """Store the current state of the canvas for modification tracking."""
        self.last_saved_state = [row[:] for row in self.canvas]
        self.modified = False

    def is_modified(self):
        """Check if the canvas has been modified since last save."""
        if self.last_saved_state is None:
            return False
        return any(
            self.canvas[y][x] != self.last_saved_state[y][x]
            for y in range(len(self.canvas))
            for x in range(len(self.canvas[0]))
        )

    def ensure_canvas_size(self, y: int, x: int):
        """Ensure canvas is large enough to include point (y,x)"""
        # Calculate needed dimensions with more generous padding
        needed_height = y + 20  # More padding for vertical growth
        needed_width = x + 20  # More padding for horizontal growth

        # Expand height if needed
        while needed_height >= self.canvas_height:
            new_row = [" " for _ in range(self.canvas_width)]
            self.canvas.append(new_row)
            self.canvas_height += 1

        # Expand width if needed
        if needed_width >= self.canvas_width:
            new_width = needed_width
            for row in self.canvas:
                row.extend([" " for _ in range(new_width - self.canvas_width)])
            self.canvas_width = new_width

    def adjust_viewport(self):
        """Adjust viewport to keep cursor visible with padding"""
        # Add padding to viewport adjustments
        padding = 5

        # Calculate viewport boundaries
        max_viewport_y = max(0, self.canvas_height - (curses.LINES - 1))
        max_viewport_x = max(0, self.canvas_width - (curses.COLS - 1))

        # Adjust vertical viewport
        if self.cursor_y < self.viewport_y + padding:
            self.viewport_y = max(0, self.cursor_y - padding)
        elif self.cursor_y >= self.viewport_y + curses.LINES - 1 - padding:
            self.viewport_y = min(
                max_viewport_y, self.cursor_y - curses.LINES + 1 + padding
            )

        # Adjust horizontal viewport
        if self.cursor_x < self.viewport_x + padding:
            self.viewport_x = max(0, self.cursor_x - padding)
        elif self.cursor_x >= self.viewport_x + curses.COLS - 1 - padding:
            self.viewport_x = min(
                max_viewport_x, self.cursor_x - curses.COLS + 1 + padding
            )

    def draw_canvas(self):
        self.stdscr.clear()

        # Calculate visible area
        visible_height = min(curses.LINES - 1, self.canvas_height - self.viewport_y)
        visible_width = min(curses.COLS - 1, self.canvas_width - self.viewport_x)

        # Get preview characters only for visible area if in drawing mode
        preview_chars = {}  # Use dict for faster lookup
        if self.drawing_start:
            y1, x1 = self.drawing_start
            y2, x2 = self.cursor_y, self.cursor_x

            # Calculate viewport boundaries
            view_y1 = self.viewport_y
            view_y2 = self.viewport_y + visible_height
            view_x1 = self.viewport_x
            view_x2 = self.viewport_x + visible_width

            if self.mode == Mode.LINE:
                preview_chars = self.get_preview_line_viewport(
                    y1, x1, y2, x2, view_y1, view_y2, view_x1, view_x2
                )
            elif self.mode == Mode.THIN_LINE:
                preview_chars = self.get_preview_thin_line_viewport(
                    y1, x1, y2, x2, view_y1, view_y2, view_x1, view_x2
                )
            elif self.mode == Mode.RECTANGLE:
                preview_chars = self.get_preview_rectangle_viewport(
                    y1, x1, y2, x2, view_y1, view_y2, view_x1, view_x2
                )
            elif self.mode == Mode.ERASE:
                preview_chars = self.get_preview_erase_viewport(
                    y1, x1, y2, x2, view_y1, view_y2, view_x1, view_x2
                )

        # Draw visible portion of canvas
        for y in range(visible_height):
            for x in range(visible_width):
                canvas_y = y + self.viewport_y
                canvas_x = x + self.viewport_x
                try:
                    # Check if current position has a preview character
                    preview_key = (canvas_y, canvas_x)
                    if preview_key in preview_chars:
                        # Draw preview character
                        color = curses.color_pair(4 if self.mode == Mode.ERASE else 3)
                        self.stdscr.attron(color)
                        self.stdscr.addch(y, x, preview_chars[preview_key])
                        self.stdscr.attroff(color)
                    else:
                        # Draw base canvas character
                        self.stdscr.addch(y, x, self.canvas[canvas_y][canvas_x])
                except curses.error:
                    pass

        # Update status line with canvas info
        status = (
            f" {self.mode.value} | Cursor: ({self.cursor_x},{self.cursor_y}) | "
            f"Canvas: {self.canvas_width}x{self.canvas_height} | "
            f"Viewport: ({self.viewport_x},{self.viewport_y}) | "
            f"{self.status_message}"
        )

        # Draw status line
        try:
            self.stdscr.attron(curses.color_pair(2))
            self.stdscr.addstr(curses.LINES - 1, 0, status[: curses.COLS - 1])
            self.stdscr.attroff(curses.color_pair(2))

            # Draw command line if in command mode
            if self.mode == Mode.COMMAND:
                self.stdscr.addstr(curses.LINES - 1, 0, ":" + self.command_buffer)

            # Calculate cursor position relative to viewport
            screen_y = self.cursor_y - self.viewport_y
            screen_x = self.cursor_x - self.viewport_x

            # Only move cursor if it's in the visible area
            if 0 <= screen_y < curses.LINES - 1 and 0 <= screen_x < curses.COLS - 1:
                self.stdscr.move(screen_y, screen_x)
            else:
                # If cursor is outside visible area, move it to top-left
                self.stdscr.move(0, 0)

            # In command mode, position cursor after the command text
            if self.mode == Mode.COMMAND:
                self.stdscr.move(curses.LINES - 1, len(self.command_buffer) + 1)

        except curses.error:
            # If any curses operation fails, ensure cursor is in a safe position
            self.stdscr.move(0, 0)

        self.stdscr.refresh()

    def get_preview_line_viewport(
        self,
        y1: int,
        x1: int,
        y2: int,
        x2: int,
        view_y1: int,
        view_y2: int,
        view_x1: int,
        view_x2: int,
    ) -> dict:
        """Get preview characters for a line, but only within viewport."""
        preview = {}
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        x, y = x1, y1

        # Determine slope direction
        sx = 1 if x2 > x1 else -1
        sy = 1 if y2 > y1 else -1

        # Choose diagonal character based on slope
        if dx > dy:
            err = dx / 2
            while x != x2:
                # Only add if point is in viewport
                if view_y1 <= y < view_y2 and view_x1 <= x < view_x2:
                    char = self.get_diagonal_char(
                        dx, dy, not ((x2 > x1 and y2 > y1) or (x2 < x1 and y2 < y1))
                    )
                    preview[(y, x)] = char
                err -= dy
                if err < 0:
                    y += sy
                    err += dx
                x += sx
        else:
            err = dy / 2
            while y != y2:
                # Only add if point is in viewport
                if view_y1 <= y < view_y2 and view_x1 <= x < view_x2:
                    char = self.get_diagonal_char(
                        dx, dy, not ((x2 > x1 and y2 > y1) or (x2 < x1 and y2 < y1))
                    )
                    preview[(y, x)] = char
                err -= dx
                if err < 0:
                    x += sx
                    err += dy
                y += sy

        # Add final point if in viewport
        if view_y1 <= y2 < view_y2 and view_x1 <= x2 < view_x2:
            char = self.get_diagonal_char(
                dx, dy, not ((x2 > x1 and y2 > y1) or (x2 < x1 and y2 < y1))
            )
            preview[(y2, x2)] = char

        return preview

    def get_preview_thin_line_viewport(
        self,
        y1: int,
        x1: int,
        y2: int,
        x2: int,
        view_y1: int,
        view_y2: int,
        view_x1: int,
        view_x2: int,
    ) -> dict:
        """Get preview characters for a thin line, but only within viewport."""
        preview = {}
        points = []
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        x, y = x1, y1
        sx = 1 if x2 > x1 else -1
        sy = 1 if y2 > y1 else -1

        # Collect all points using Bresenham's algorithm
        if dx > dy:
            err = dx / 2
            while x != x2:
                if view_y1 <= y < view_y2 and view_x1 <= x < view_x2:
                    points.append((y, x))
                err -= dy
                if err < 0:
                    y += sy
                    err += dx
                x += sx
        else:
            err = dy / 2
            while y != y2:
                if view_y1 <= y < view_y2 and view_x1 <= x < view_x2:
                    points.append((y, x))
                err -= dx
                if err < 0:
                    x += sx
                    err += dy
                y += sy

        if view_y1 <= y2 < view_y2 and view_x1 <= x2 < view_x2:
            points.append((y2, x2))

        # Generate preview characters only for visible points
        for i, (y, x) in enumerate(points):
            if i == 0:
                next_y, next_x = points[1] if len(points) > 1 else (y2, x2)
                char = self.get_thin_line_char(None, (next_y - y, next_x - x))
            elif i == len(points) - 1:
                prev_y, prev_x = points[i - 1]
                char = self.get_thin_line_char((y - prev_y, x - prev_x), None)
            else:
                prev_y, prev_x = points[i - 1]
                next_y, next_x = points[i + 1]
                char = self.get_thin_line_char(
                    (y - prev_y, x - prev_x), (next_y - y, next_x - x)
                )
            preview[(y, x)] = char

        return preview

    def get_preview_rectangle_viewport(
        self,
        y1: int,
        x1: int,
        y2: int,
        x2: int,
        view_y1: int,
        view_y2: int,
        view_x1: int,
        view_x2: int,
    ) -> dict:
        """Get preview characters for a rectangle, but only within viewport."""
        preview = {}
        min_y, max_y = min(y1, y2), max(y1, y2)
        min_x, max_x = min(x1, x2), max(x1, x2)

        # Only process lines that could be visible
        if not (
            min_y > view_y2 or max_y < view_y1 or min_x > view_x2 or max_x < view_x1
        ):

            # Draw horizontal lines
            for x in range(min_x, max_x + 1):
                # Top edge
                if view_y1 <= min_y < view_y2 and view_x1 <= x < view_x2:
                    preview[(min_y, x)] = "─"
                # Bottom edge
                if view_y1 <= max_y < view_y2 and view_x1 <= x < view_x2:
                    preview[(max_y, x)] = "─"

            # Draw vertical lines
            for y in range(min_y, max_y + 1):
                # Left edge
                if view_y1 <= y < view_y2 and view_x1 <= min_x < view_x2:
                    preview[(y, min_x)] = "│"
                # Right edge
                if view_y1 <= y < view_y2 and view_x1 <= max_x < view_x2:
                    preview[(y, max_x)] = "│"

            # Draw corners if they're in viewport
            if view_y1 <= min_y < view_y2 and view_x1 <= min_x < view_x2:
                preview[(min_y, min_x)] = "┌"  # Top-left
            if view_y1 <= min_y < view_y2 and view_x1 <= max_x < view_x2:
                preview[(min_y, max_x)] = "┐"  # Top-right
            if view_y1 <= max_y < view_y2 and view_x1 <= min_x < view_x2:
                preview[(max_y, min_x)] = "└"  # Bottom-left
            if view_y1 <= max_y < view_y2 and view_x1 <= max_x < view_x2:
                preview[(max_y, max_x)] = "┘"  # Bottom-right

        return preview

    def get_preview_erase_viewport(
        self,
        y1: int,
        x1: int,
        y2: int,
        x2: int,
        view_y1: int,
        view_y2: int,
        view_x1: int,
        view_x2: int,
    ) -> dict:
        """Get preview characters for erase mode, but only within viewport."""
        preview = {}
        min_y, max_y = min(y1, y2), max(y1, y2)
        min_x, max_x = min(x1, x2), max(x1, x2)

        # Skip if completely outside viewport
        if min_y > view_y2 or max_y < view_y1 or min_x > view_x2 or max_x < view_x1:
            return preview

        # Calculate visible region
        visible_min_y = max(min_y, view_y1)
        visible_max_y = min(max_y, view_y2)
        visible_min_x = max(min_x, view_x1)
        visible_max_x = min(max_x, view_x2)

        # Fill the visible area with preview characters
        for y in range(visible_min_y, visible_max_y):
            for x in range(visible_min_x, visible_max_x):
                preview[(y, x)] = " "  # Use space character for erase preview

        return preview

    def save_state(self):
        """Save current canvas state for undo."""
        # Save both the canvas content and its dimensions
        state = {
            "canvas": [row[:] for row in self.canvas],
            "width": self.canvas_width,
            "height": self.canvas_height,
        }
        self.undo_stack.append(state)
        # Clear redo stack when new changes are made
        self.redo_stack.clear()
        # Limit undo stack size
        if len(self.undo_stack) > self.max_history:
            self.undo_stack.pop(0)

    def restore_state(self, state):
        """Restore canvas to a given state."""
        # Restore canvas dimensions
        self.canvas_width = state["width"]
        self.canvas_height = state["height"]

        # Create new canvas with saved dimensions
        self.canvas = [row[:] for row in state["canvas"]]

    def undo(self):
        """Undo last change."""
        if not self.undo_stack:
            self.status_message = "Nothing to undo"
            return

        # Save current state to redo stack
        current_state = {
            "canvas": [row[:] for row in self.canvas],
            "width": self.canvas_width,
            "height": self.canvas_height,
        }
        self.redo_stack.append(current_state)

        # Restore previous state
        state = self.undo_stack.pop()
        self.restore_state(state)
        self.status_message = "Undo"

    def redo(self):
        """Redo last undone change."""
        if not self.redo_stack:
            self.status_message = "Nothing to redo"
            return

        # Save current state to undo stack
        current_state = {
            "canvas": [row[:] for row in self.canvas],
            "width": self.canvas_width,
            "height": self.canvas_height,
        }
        self.undo_stack.append(current_state)

        # Restore redo state
        state = self.redo_stack.pop()
        self.restore_state(state)
        self.status_message = "Redo"

    def handle_normal_mode(self, ch: int):
        current_time = time.time()
        new_y, new_x = self.cursor_y, self.cursor_x

        # Add help menu trigger
        if ch == ord("?"):
            self.show_help_menu()
            return

        # Handle command sequences (gg)
        if self.command_sequence:
            if current_time - self.last_command_time > self.command_timeout:
                self.command_sequence = ""
            elif self.command_sequence == "g" and ch == ord("g"):
                new_y = 0
                new_x = 0
                self.command_sequence = ""
                self.last_command_time = 0
                self.adjust_viewport()
                self.cursor_y, self.cursor_x = new_y, new_x
                return

        if ch == ord("g"):
            self.command_sequence = "g"
            self.last_command_time = current_time
            return
        elif ch == ord("G"):  # Shift + g - go to bottom
            for y in range(self.canvas_height - 1, -1, -1):
                if any(self.canvas[y][x] != " " for x in range(self.canvas_width)):
                    new_y = y
                    break
            new_x = 0
        elif ch == ord("$"):  # End of line
            # Find last non-space character in current line
            for x in range(self.canvas_width - 1, -1, -1):
                if self.canvas[self.cursor_y][x] != " ":
                    new_x = x
                    break
        elif ch == ord("0"):  # Start of line
            new_x = 0
        elif ch == ord("b"):  # Backward word navigation
            # Find previous word
            found = False
            x, y = self.cursor_x, self.cursor_y

            while y >= 0 and not found:
                # If at start of line, move to previous line
                if x <= 0:
                    y -= 1
                    if y >= 0:
                        x = self.canvas_width - 1
                    continue

                # If we're on a space, look for non-space backwards
                if self.canvas[y][x] == " ":
                    # Skip spaces backwards
                    while x > 0 and self.canvas[y][x - 1] == " ":
                        x -= 1
                    if x > 0:  # Found a non-space after space
                        while x > 0 and self.canvas[y][x - 1] != " ":
                            x -= 1
                        found = True
                else:
                    # On a word, first check if we're at its start
                    if x == 0 or self.canvas[y][x - 1] == " ":
                        # At start of word, need to find previous word
                        x -= 1  # Move back one to trigger previous word search
                    else:
                        # In middle of word, move to its start
                        while x > 0 and self.canvas[y][x - 1] != " ":
                            x -= 1
                        found = True

                if found:
                    new_y, new_x = y, x
                    break
        elif ch == ord("w"):  # Word navigation
            # Find next word
            found = False
            x, y = self.cursor_x, self.cursor_y

            while y < self.canvas_height and not found:
                while x < self.canvas_width:
                    # If we're on a space, look for non-space
                    if self.canvas[y][x] == " ":
                        while x < self.canvas_width and self.canvas[y][x] == " ":
                            x += 1
                        if x < self.canvas_width:
                            found = True
                            break
                    # If we're on non-space, look for space
                    else:
                        while x < self.canvas_width and self.canvas[y][x] != " ":
                            x += 1
                        while x < self.canvas_width and self.canvas[y][x] == " ":
                            x += 1
                        if x < self.canvas_width:
                            found = True
                            break

                if not found:
                    # Move to start of next line if we didn't find a word
                    y += 1
                    x = 0

                if found:
                    new_y, new_x = y, x
                    break

        # Existing movement handlers
        elif ch == ord("h"):
            new_x = max(0, self.cursor_x - 1)
        elif ch == ord("l"):
            new_x = self.cursor_x + 1
        elif ch == ord("k"):
            new_y = max(0, self.cursor_y - 1)
        elif ch == ord("j"):
            new_y = self.cursor_y + 1
        # Handle Shift + movement keys
        elif ch == ord("H"):  # Shift + h
            new_y, new_x = self.find_next_char_in_direction(
                "left", self.cursor_y, self.cursor_x
            )
        elif ch == ord("L"):  # Shift + l
            new_y, new_x = self.find_next_char_in_direction(
                "right", self.cursor_y, self.cursor_x
            )
        elif ch == ord("K"):  # Shift + k
            new_y, new_x = self.find_next_char_in_direction(
                "up", self.cursor_y, self.cursor_x
            )
        elif ch == ord("J"):  # Shift + j
            new_y, new_x = self.find_next_char_in_direction(
                "down", self.cursor_y, self.cursor_x
            )
        elif ch == ord("i"):
            self.mode = Mode.INSERT
        elif ch == ord("v"):
            self.mode = Mode.LINE
            self.drawing_start = (self.cursor_y, self.cursor_x)
        elif ch == ord("V"):  # Capital V for thin line
            self.mode = Mode.THIN_LINE
            self.drawing_start = (self.cursor_y, self.cursor_x)
        elif ch == ord("r"):
            self.mode = Mode.RECTANGLE
            self.drawing_start = (self.cursor_y, self.cursor_x)
        elif ch == ord("e"):
            self.mode = Mode.ERASE
        elif ch == ord(":"):
            self.mode = Mode.COMMAND
            self.command_buffer = ""
        elif ch == ord("u"):  # Undo
            self.undo()
        elif ch == 18:  # Ctrl + R (ASCII 18 is Ctrl+R)
            self.redo()

        # Update cursor position and adjust canvas/viewport
        if new_y != self.cursor_y or new_x != self.cursor_x:
            self.ensure_canvas_size(new_y, new_x)
            self.cursor_y, self.cursor_x = new_y, new_x
            self.adjust_viewport()

    def handle_insert_mode(self, ch: int):
        if ch == 27:  # ESC
            self.mode = Mode.NORMAL
        elif ch in (curses.KEY_BACKSPACE, 127):  # Backspace
            if self.cursor_x > 0:
                self.save_state()  # Save state before deleting
                self.cursor_x -= 1
                self.canvas[self.cursor_y][self.cursor_x] = " "
        elif 32 <= ch <= 126:  # Printable characters
            if self.cursor_x < curses.COLS - 2:
                self.save_state()  # Save state before inserting
                self.canvas[self.cursor_y][self.cursor_x] = chr(ch)
                self.cursor_x += 1

    def draw_line(self, y1: int, x1: int, y2: int, x2: int):
        self.save_state()  # Save state before drawing
        # Handle special cases first
        if x1 == x2:  # Vertical line
            for y in range(min(y1, y2), max(y1, y2) + 1):
                self.canvas[y][x1] = "│"
        elif y1 == y2:  # Horizontal line
            for x in range(min(x1, x2), max(x1, x2) + 1):
                self.canvas[y1][x] = "─"
        else:  # Diagonal line
            dx = abs(x2 - x1)
            dy = abs(y2 - y1)
            x, y = x1, y1

            # Determine slope direction
            sx = 1 if x2 > x1 else -1
            sy = 1 if y2 > y1 else -1

            # Choose diagonal character based on slope direction and angle
            is_forward_slash = not ((x2 > x1 and y2 > y1) or (x2 < x1 and y2 < y1))
            char = self.get_diagonal_char(dx, dy, is_forward_slash)

            if dx > dy:
                err = dx / 2
                while x != x2:
                    self.canvas[y][x] = char
                    err -= dy
                    if err < 0:
                        y += sy
                        err += dx
                    x += sx
            else:
                err = dy / 2
                while y != y2:
                    self.canvas[y][x] = char
                    err -= dx
                    if err < 0:
                        x += sx
                        err += dy
                    y += sy

            # Draw the final point
            self.canvas[y2][x2] = char

        # Handle intersections
        if self.canvas[y1][x1] in "│─":
            self.canvas[y1][x1] = "┼"
        if self.canvas[y2][x2] in "│─":
            self.canvas[y2][x2] = "┼"

    def draw_rectangle(self, y1: int, x1: int, y2: int, x2: int):
        self.save_state()  # Save state before drawing
        # Draw horizontal lines
        for x in range(min(x1, x2), max(x1, x2) + 1):
            self.canvas[y1][x] = "─"
            self.canvas[y2][x] = "─"

        # Draw vertical lines
        for y in range(min(y1, y2), max(y1, y2) + 1):
            self.canvas[y][x1] = "│"
            self.canvas[y][x2] = "│"

        # Draw corners
        self.canvas[y1][x1] = "┌"
        self.canvas[y1][x2] = "┐"
        self.canvas[y2][x1] = "└"
        self.canvas[y2][x2] = "┘"

    def handle_line_mode(self, ch: int):
        if not self.drawing_start:
            self.mode = Mode.NORMAL
            return

        if ch == ord(" "):  # Finish line
            self.draw_line(
                self.drawing_start[0],
                self.drawing_start[1],
                self.cursor_y,
                self.cursor_x,
            )
            self.mode = Mode.NORMAL
            self.drawing_start = None
        elif ch == 27:  # ESC
            self.mode = Mode.NORMAL
            self.drawing_start = None
        else:
            self.handle_normal_mode(ch)

    def handle_rectangle_mode(self, ch: int):
        if not self.drawing_start:
            self.mode = Mode.NORMAL
            return

        if ch == ord(" "):  # Finish rectangle
            self.draw_rectangle(
                self.drawing_start[0],
                self.drawing_start[1],
                self.cursor_y,
                self.cursor_x,
            )
            self.mode = Mode.NORMAL
            self.drawing_start = None
        elif ch == 27:  # ESC
            self.mode = Mode.NORMAL
            self.drawing_start = None
        else:
            self.handle_normal_mode(ch)

    def save_diagram(self, filename: str | None = None):
        """Save diagram to file. Uses current_file if filename is not provided."""
        if filename is None:
            if self.current_file is None:
                self.status_message = "No file name specified"
                return False
            filename = self.current_file

        try:
            with open(filename, "w", encoding="utf-8") as f:
                for row in self.canvas:
                    f.write("".join(row).rstrip() + "\n")
            self.status_message = f"Saved to {filename}"
            self.current_file = filename  # Update current file name
            self.update_saved_state()
            return True
        except Exception as e:
            self.status_message = f"Error saving: {str(e)}"
            return False

    def load_diagram(self, filename: str):
        try:
            with open(filename, "r", encoding="utf-8") as f:
                lines = f.readlines()

            # Calculate required canvas size from file content
            content_height = len(lines)
            content_width = max(len(line.rstrip("\n")) for line in lines)

            # Ensure canvas is large enough for the content
            self.ensure_canvas_size(content_height + 5, content_width + 5)

            # Clear current canvas first
            for y in range(self.canvas_height):
                for x in range(self.canvas_width):
                    self.canvas[y][x] = " "

            # Copy file contents to canvas
            for y, line in enumerate(lines):
                for x, char in enumerate(line.rstrip("\n")):
                    self.canvas[y][x] = char

            self.status_message = f"Loaded from {filename}"
            self.current_file = filename
            self.update_saved_state()
        except Exception as e:
            self.status_message = f"Error loading: {str(e)}"

    def handle_command_mode(self, ch: int):
        if ch == 27:  # ESC
            self.mode = Mode.NORMAL
            self.command_buffer = ""
        elif ch == 10:  # Enter
            if self.command_buffer.startswith("w "):  # Save with filename
                filename = self.command_buffer[2:].strip()
                if filename:
                    self.save_diagram(filename)
            elif self.command_buffer == "w":  # Save current file
                self.save_diagram()
            elif self.command_buffer == "q":  # Quit
                if self.modified:
                    self.status_message = (
                        "Warning: Unsaved changes! Use :q! to force quit"
                    )
                else:
                    sys.exit(0)
            elif self.command_buffer == "q!":  # Force quit
                sys.exit(0)
            elif self.command_buffer == "wq":  # Save current file and quit
                if self.save_diagram():  # Try to save with current filename
                    sys.exit(0)
            elif self.command_buffer.startswith(
                "wq "
            ):  # Save with new filename and quit
                filename = self.command_buffer[3:].strip()
                if filename:
                    self.save_diagram(filename)
                    sys.exit(0)
            elif self.command_buffer.startswith("e "):  # Load/edit file
                if self.modified:
                    self.status_message = (
                        "Warning: Unsaved changes! Use :e! to force load"
                    )
                else:
                    filename = self.command_buffer[2:].strip()
                    if filename:
                        self.load_diagram(filename)
            elif self.command_buffer.startswith("e! "):  # Force load file
                filename = self.command_buffer[3:].strip()
                if filename:
                    self.load_diagram(filename)
            self.mode = Mode.NORMAL
            self.command_buffer = ""
        elif ch in (curses.KEY_BACKSPACE, 127):  # Backspace
            self.command_buffer = self.command_buffer[:-1]
        else:
            self.command_buffer += chr(ch)

    def erase_area(self, y1: int, x1: int, y2: int, x2: int):
        self.save_state()  # Save state before erasing
        """Erase a rectangular area by filling it with spaces."""
        min_y, max_y = min(y1, y2), max(y1, y2)
        min_x, max_x = min(x1, x2), max(x1, x2)

        for y in range(min_y, max_y + 1):
            for x in range(min_x, max_x + 1):
                self.canvas[y][x] = " "

    def handle_erase_mode(self, ch: int):
        if ch == 27:  # ESC
            self.mode = Mode.NORMAL
            self.drawing_start = None
            return

        if not self.drawing_start:
            self.drawing_start = (self.cursor_y, self.cursor_x)

        if ch == ord(" "):  # Finish erasing
            self.erase_area(
                self.drawing_start[0],
                self.drawing_start[1],
                self.cursor_y,
                self.cursor_x,
            )
            self.mode = Mode.NORMAL
            self.drawing_start = None
        else:
            self.handle_normal_mode(ch)

    def draw_thin_line(self, y1: int, x1: int, y2: int, x2: int):
        """Draw a line that is always 1 character wide using careful point selection."""
        self.save_state()
        points = []
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        x, y = x1, y1
        sx = 1 if x2 > x1 else -1
        sy = 1 if y2 > y1 else -1

        # Bresenham's line algorithm modified to store points
        if dx > dy:
            err = dx / 2
            while x != x2:
                points.append((y, x))
                err -= dy
                if err < 0:
                    y += sy
                    err += dx
                x += sx
        else:
            err = dy / 2
            while y != y2:
                points.append((y, x))
                err -= dx
                if err < 0:
                    x += sx
                    err += dy
                y += sy
        points.append((y2, x2))

        # Draw the line using appropriate characters based on local direction
        for i, (y, x) in enumerate(points):
            if i == 0:  # First point
                next_y, next_x = points[1]
                char = self.get_thin_line_char(None, (next_y - y, next_x - x))
            elif i == len(points) - 1:  # Last point
                prev_y, prev_x = points[i - 1]
                char = self.get_thin_line_char((y - prev_y, x - prev_x), None)
            else:  # Middle points
                prev_y, prev_x = points[i - 1]
                next_y, next_x = points[i + 1]
                char = self.get_thin_line_char(
                    (y - prev_y, x - prev_x), (next_y - y, next_x - x)
                )
            self.canvas[y][x] = char

    def get_thin_line_char(self, prev_dir, next_dir):
        """Get the appropriate character for thin line based on directions."""
        if prev_dir is None:  # Start point
            dy, dx = next_dir
            if dx == 0:
                return "│"
            elif dy == 0:
                return "─"
            return "/" if (dy * dx) < 0 else "\\"

        if next_dir is None:  # End point
            dy, dx = prev_dir
            if dx == 0:
                return "│"
            elif dy == 0:
                return "─"
            return "/" if (dy * dx) < 0 else "\\"

        # Middle points - determine based on both directions
        prev_dy, prev_dx = prev_dir
        next_dy, next_dx = next_dir

        # Straight lines
        if prev_dx == next_dx == 0:  # Vertical
            return "│"
        if prev_dy == next_dy == 0:  # Horizontal
            return "─"

        # For any direction change, use sloped characters instead of corners
        if (prev_dy * next_dx) < 0 or (next_dy * prev_dx) < 0:
            return "/"  # Use forward slash when directions change sign
        else:
            return "\\"  # Use backslash when directions maintain sign

        # Remove the corner cases as we'll use slashes instead

    def handle_thin_line_mode(self, ch: int):
        if not self.drawing_start:
            self.mode = Mode.NORMAL
            return

        if ch == ord(" "):  # Finish line
            self.draw_thin_line(
                self.drawing_start[0],
                self.drawing_start[1],
                self.cursor_y,
                self.cursor_x,
            )
            self.mode = Mode.NORMAL
            self.drawing_start = None
        elif ch == 27:  # ESC
            self.mode = Mode.NORMAL
            self.drawing_start = None
        else:
            self.handle_normal_mode(ch)

    def show_help_menu(self):
        """Display help menu overlay."""
        help_text = [
            "ASCII Diagram Creator - Help Menu",
            "─" * 40,
            "Navigation:",
            "  h,j,k,l      Move cursor",
            "  H,J,K,L      Jump to next char/space",
            "  w            Move to next word",
            "  b            Move to previous word",
            "  0            Start of line",
            "  $            End of line",
            "  gg           Top of diagram",
            "  G            Bottom of diagram",
            "",
            "Modes:",
            "  i            Insert text mode",
            "  v            Line drawing mode",
            "  V            Thin line mode",
            "  r            Rectangle mode",
            "  e            Erase mode",
            "  ESC          Return to normal mode",
            "",
            "Drawing:",
            "  Space        Commit shape/line",
            "  ESC          Cancel drawing",
            "",
            "File Operations:",
            "  :w filename  Save diagram",
            "  :w          Save current file",
            "  :q          Quit",
            "  :q!         Force quit",
            "  :wq         Save and quit",
            "  :e file     Load file",
            "",
            "Edit:",
            "  u           Undo",
            "  Ctrl+r      Redo",
            "",
            "Press any key to close help",
        ]

        # Calculate dimensions for centered box
        box_height = len(help_text)
        box_width = max(len(line) for line in help_text) + 4
        start_y = max(0, (curses.LINES - box_height) // 2)
        start_x = max(0, (curses.COLS - box_width) // 2)

        # Create help window
        help_win = curses.newwin(box_height + 2, box_width, start_y, start_x)
        help_win.bkgd(" ", curses.color_pair(1))
        help_win.box()

        # Display help text
        for i, line in enumerate(help_text):
            try:
                if i == 0:  # Title in reverse video
                    help_win.attron(curses.A_REVERSE)
                    help_win.addstr(i + 1, 2, line.center(box_width - 4))
                    help_win.attroff(curses.A_REVERSE)
                else:
                    help_win.addstr(i + 1, 2, line)
            except curses.error:
                pass

        help_win.refresh()
        help_win.getch()  # Wait for any key press
        help_win.clear()
        self.stdscr.clear()
        self.draw_canvas()  # Redraw the main canvas

    def run(self):
        while True:
            self.draw_canvas()
            ch = self.stdscr.getch()

            if self.mode == Mode.NORMAL:
                self.handle_normal_mode(ch)
            elif self.mode == Mode.INSERT:
                self.handle_insert_mode(ch)
            elif self.mode == Mode.LINE:
                self.handle_line_mode(ch)
            elif self.mode == Mode.RECTANGLE:
                self.handle_rectangle_mode(ch)
            elif self.mode == Mode.COMMAND:
                self.handle_command_mode(ch)
            elif self.mode == Mode.ERASE:
                self.handle_erase_mode(ch)
            elif self.mode == Mode.THIN_LINE:
                self.handle_thin_line_mode(ch)
            elif ch == ord("?"):
                self.show_help_menu()


def main(stdscr):
    editor = DiagramEditor(stdscr)
    editor.run()


if __name__ == "__main__":
    curses.wrapper(main)
