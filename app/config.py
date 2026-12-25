from pydantic_settings import BaseSettings, SettingsConfigDict
class Settings(BaseSettings):
 model_config=SettingsConfigDict(env_file='.env',extra='ignore')
 tz:str='Europe/Berlin';youtube_api_key:str='';admin_password:str='change-me';data_dir:str='/app/data';max_video_minutes:int=12;max_requests_per_guest:int=3;search_cache_hours:int=168;search_min_length:int=3;search_results:int=50;youtube_search_daily_limit:int=100;youtube_search_warning_at:int=80;youtube_search_hard_stop_at:int=98;base_playlist_recent_exclude:int=20;queue_prefetch_interval:float=3
settings=Settings()
