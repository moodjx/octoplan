"""
Spire Modules

Low-level I/O modules used by Spires in the Vert.x 5-inspired architecture.
These are "hot modules" that Spires call directly without business logic awareness,
similar to calling vertx-mqtt or vertx-memcached in a Vert.x application.

Organization:
- connections/: Connection managers (MongoDB, Memcached)
- cache/: Cache service and protocol definitions
- llm/: LLM client implementations (Gemini, etc.)

Business logic modules (repositories, services) are at app-level:
- app/repositories/: Database repositories
- app/services/: Business services
- app/core/: Domain models and pure business logic
"""

__all__ = []
