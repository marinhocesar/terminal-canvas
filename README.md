# ASCII Diagram Creator

A terminal-based diagram creation tool with vim-like keybindings for creating ASCII diagrams, flowcharts, and technical drawings.

## Features

- Multiple drawing modes (normal lines, thin lines, rectangles)
- Vim-like navigation and commands
- Text insertion
- Eraser tool
- Dynamic canvas that grows as needed
- Save and load diagrams
- Undo/Redo functionality
- Preview of shapes before drawing
- Smart cursor movement

## Navigation Controls

### Basic Movement

- `h`, `j`, `k`, `l` - Move cursor left, down, up, right
- `H`, `J`, `K`, `L` - Jump to next character/empty space in direction
- `w` - Move to next word
- `b` - Move to previous word
- `0` - Move to start of line
- `$` - Move to end of line
- `gg` - Move to top of diagram
- `G` - Move to bottom of diagram

### Drawing Modes

- `i` - Enter insert mode (for typing text)
- `v` - Enter line drawing mode (thick lines)
- `V` - Enter thin line drawing mode
- `r` - Enter rectangle mode
- `e` - Enter erase mode
- `ESC` - Return to normal mode

### Mode Usage

#### Insert Mode (`i`)

- Type any character to add text
- `Backspace` to delete
- `ESC` to exit insert mode

#### Line Drawing Mode (`v` or `V`)

1. Press `v` for thick lines or `V` for thin lines
2. Move cursor to draw (yellow preview shown)
3. Press `Space` to commit the line
4. `ESC` to cancel

#### Rectangle Mode (`r`)

1. Press `r` to start
2. Move cursor to set opposite corner (yellow preview shown)
3. Press `Space` to draw the rectangle
4. `ESC` to cancel

#### Erase Mode (`e`)

1. Press `e` to start
2. Move cursor to select area (red preview shown)
3. Press `Space` to erase the selected area
4. `ESC` to cancel

### File Operations

- `:w filename` - Save diagram to file
- `:w` - Save to current file
- `:q` - Quit (warns if unsaved changes)
- `:q!` - Force quit without saving
- `:wq` - Save and quit
- `:e filename` - Load file (warns if unsaved changes)
- `:e! filename` - Force load file

### Edit Operations

- `u` - Undo
- `Ctrl+r` - Redo

### Help

- `?` - Show help menu with all commands

## Installation

```bash
pip install -r requirements.txt
python main.py
```

## Tips

- The canvas automatically grows as you draw near the edges
- Use thin lines (`V`) for more detailed diagrams
- Preview is shown in yellow before committing shapes
- Eraser preview is shown in red
- The status line shows current mode, cursor position, and canvas size
