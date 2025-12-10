# OctoPlan

AI-powered Telegram calendar assistant with enterprise-grade event-driven architecture.

## Overview

Natural language calendar management through Telegram, powered by Google Gemini AI with Google Calendar integration.

## Key Technologies

- **Python 3.13+** with asyncio
- **Google Gemini API** for natural language understanding
- **Model Context Protocol (MCP)** for tool calling
- **MongoDB** for persistence
- **Memcached** for caching
- **FastAPI** + **aiogram** for Telegram integration
- **Google Calendar API** with OAuth 2.0

## Architecture & Design Patterns

### Spire Architecture (Vert.x-inspired)
Event-driven actor model where each Spire owns exactly one I/O resource:
- **Actor Model**: Independent actors communicating via events
- **EventBus**: Publish/subscribe + request/reply messaging
- **Single Event Loop**: All async I/O in one asyncio loop
- **Fault Isolation**: Failures don't cascade between Spires

### Design Patterns
- **Repository Pattern**: Data access abstraction with caching
- **Service Layer**: Business logic separation
- **Write-Through Cache**: Memcached for read optimization
- **Circuit Breaker**: Fault tolerance for external APIs
- **Retry Pattern**: Resilient database operations

## Project Structure

```
app/
├── spire/                    # Event-driven architecture core
│   ├── runtime.py            # Spire orchestrator
│   ├── bus/                  # EventBus implementation
│   └── spires/               # Spire actors
│       ├── db.py             # MongoDB operations
│       ├── cache.py          # Memcached operations
│       ├── telegram.py       # Telegram webhook + bot
│       ├── llm.py            # Gemini + MCP tools
│       ├── calendar_api.py   # Google Calendar OAuth
│       └── calendar_agent.py # Message orchestration
├── core/                     # Domain models & business logic
├── repositories/             # Data access layer
├── services/                 # Business services
└── utils/                    # Shared utilities
```

## Quick Start

### Prerequisites
- Python 3.13+ with [uv](https://github.com/astral-sh/uv)
- Docker (for Memcached)
- MongoDB Atlas account
- Telegram Bot Token (from [@BotFather](https://t.me/botfather))
- Google Gemini API key
- Google OAuth credentials (for Calendar)

### Setup

```bash
# 1. Clone and configure
git clone <repository-url>
cd octoplan
cp .env.example .env
# Edit .env with your credentials

# 2. Start Memcached
./octoplan.sh memcached

# 3. Run the application
./octoplan.sh run
```

### Environment Variables

Required in `.env`:
```bash
BOT_TOKEN=your_telegram_bot_token
WEBHOOK_URL=https://your-domain.com/webhook
MONGO_URI=mongodb+srv://user:pass@cluster.mongodb.net/octoplan
GEMINI_API_KEY=your_gemini_api_key
MCP_CALENDAR_SERVICE_ACCOUNT_OAUTH_CLIENT_ID=your_oauth_client_id
MCP_CALENDAR_SERVICE_ACCOUNT_OAUTH_CLIENT_SECRET=your_oauth_client_secret
```

## How It Works

### Message Flow
```
User → Telegram → TelegramSpire → EventBus
                                      ↓
                           CalendarAgentSpire
                                      ↓
                    LLMSpire (Gemini + MCP tools)
                                      ↓
                    CalendarAPISpire (Google Calendar)
                                      ↓
                           Response → User
```

### Spire Actors
1. **TelegramSpire**: Webhook receiver + bot sender
2. **DBSpire**: MongoDB operations
3. **CacheSpire**: Memcached operations
4. **LLMSpire**: Gemini API + MCP tool execution
5. **CalendarAPISpire**: Google Calendar OAuth + API
6. **CalendarAgentSpire**: Message orchestration

## Features

- Natural language calendar management
- Timezone-aware scheduling
- Google Calendar sync
- Conversation context management
- Fault-tolerant operations

## License

MIT License - see LICENSE file for details.