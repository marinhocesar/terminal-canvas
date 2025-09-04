#!/bin/bash

# Function to check if a command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to install Poetry based on the OS
install_poetry() {
    echo "Poetry not found. Installing Poetry..."
    
    if command_exists curl; then
        curl -sSL https://install.python-poetry.org | python3 -
    elif command_exists wget; then
        wget -qO- https://install.python-poetry.org | python3 -
    else
        echo "Error: Neither curl nor wget is installed. Please install either one to proceed."
        exit 1
    fi
    
    # Add Poetry to PATH for the current session
    export PATH="$HOME/.local/bin:$PATH"
}

# Check if Poetry is installed
if ! command_exists poetry; then
    install_poetry
fi

# Verify Poetry installation
if ! command_exists poetry; then
    echo "Error: Poetry installation failed. Please install Poetry manually:"
    echo "curl -sSL https://install.python-poetry.org | python3 -"
    exit 1
fi

# Install dependencies if they're not already installed
if [ ! -d ".venv" ]; then
    echo "Installing project dependencies..."
    poetry install
fi

# Run the application
echo "Starting ASCII Diagram Creator..."
poetry run python main.py 