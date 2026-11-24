import uvicorn
from src.common.config import load_app_config


def main():
    config = load_app_config()
    print(f"🚀 Starting {config.app_name} on {config.server.host}:{config.server.port}...")
    uvicorn.run(
        "src.api.main:app",
        host=config.server.host,
        port=config.server.port,
        reload=False
    )


if __name__ == "__main__":
    main()
