#!/bin/bash
# OctoPlan - Simple script for running the application and tests
set -e

# Simple logging functions
info() { echo "ℹ️  $1"; }
success() { echo "✅ $1"; }
error() { echo "❌ $1"; exit 1; }

show_usage() {
    cat << EOF
OctoPlan - Simple Management Script

Commands:
  run              Run the application
  newrun           Run the application with purging database and cache
  test             Run tests with pytest
  memcached        Start Memcached container
  purge-cache      Clear all Memcached data
  purge-database   Clear all MongoDB data
  install          Install octoplan as global command
  help             Show this help

Examples:
  $0 run           $0 test           $0 install
EOF
}

run_app() {
    info "Starting OctoPlan..."
    [ ! -f ".env" ] && error ".env file not found. Copy .env.example to .env"
    command -v uv >/dev/null || error "uv not installed. Get it: curl -LsSf https://astral.sh/uv/install.sh | sh"

    uv sync && uv run python -m app.main dev
}

newrun_app() {
    info "Starting OctoPlan with purging database and cache..."
    purge_database
    purge_cache
    run_app
}

start_memcached() {
    info "Starting Memcached..."
    command -v docker >/dev/null || error "Docker not installed"

    cd build && docker compose -f docker-compose.memcached.yml up -d
    success "Memcached started on localhost:11211"
}

purge_cache() {
    info "Purging Memcached cache..."
    command -v docker >/dev/null || error "Docker not installed"
    docker ps --format "{{.Names}}" | grep -q "octoplan-memcached" || error "Memcached not running. Start with: $0 memcached"

    echo -n "⚠️  Delete ALL Memcached data? (y/N): "
    read -r confirm
    [[ $confirm =~ ^[Yy] ]] || { info "Cancelled"; exit 0; }

    docker exec octoplan-memcached sh -c "echo 'flush_all' | nc localhost 11211" >/dev/null && success "Memcached cache purged"
}

purge_database() {
    info "Purging MongoDB database..."
    command -v uv >/dev/null || error "uv not installed"
    [ -f "scripts/purge_database.py" ] || error "Purge script not found"

    uv run python scripts/purge_database.py
}

install_octoplan() {
    info "Installing octoplan command..."

    PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
    mkdir -p ~/.local/bin

    cat > ~/.local/bin/octoplan << EOF
#!/bin/bash
cd "$PROJECT_DIR" && ./octoplan.sh "\$@"
EOF
    chmod +x ~/.local/bin/octoplan

    # Add to PATH if needed
    if [[ ":$PATH:" != *":$HOME/.local/bin:"* ]]; then
        echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc
        info "Added to PATH. Run: source ~/.zshrc"
    fi

    success "Installed! Try: octoplan help"
}

run_tests() {
    info "Running tests..."
    command -v uv >/dev/null || error "uv not installed"

    uv sync && uv run pytest
}

case "${1:-help}" in
    run) run_app ;;
    newrun) newrun_app ;;
    test) run_tests ;;
    memcached) start_memcached ;;
    purge-cache) purge_cache ;;
    purge-database) purge_database ;;
    install) install_octoplan ;;
    help|"") show_usage ;;
    *) error "Unknown command: $1" ;;
esac
