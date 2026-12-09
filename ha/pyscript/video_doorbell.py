import urllib.parse
import re
import requests
import functools

@service
def video_doorbell():
    entity = camera.chuangmi_ipc018_8032_video_doorbell

    try:
        stream_raw = getattr(entity, 'stream_address')
        motion_time = getattr(entity, 'motion_video_time')
        motion_time = re.sub(r'[^0-9]', '', motion_time)
        stream_enc = urllib.parse.quote(stream_raw)

        # 你 Mac 的地址：固定不用改
        mac_url = "http://192.168.0.136:5075/save_video"

        async def task():
            func = functools.partial(
                requests.post,
                mac_url,
                data={
                    "stream_address": stream_enc,
                    "motion_video_time": motion_time
                },
                timeout=15
            )
            await hass.async_add_executor_job(func)

        hass.async_create_task(task())

    except Exception as e:
        log.error(f"失败: {e}")

@service
def video_doorbell_loock():
    entity = camera.loock_418_559c_video_doorbell

    try:
        stream_raw = getattr(entity, 'stream_address')
        motion_time = getattr(entity, 'motion_video_time')
        motion_time = re.sub(r'[^0-9]', '', motion_time)
        stream_enc = urllib.parse.quote(stream_raw)

        # 你 Mac 的地址：固定不用改
        mac_url = "http://192.168.0.136:5075/save_video"

        async def task():
            func = functools.partial(
                requests.post,
                mac_url,
                data={
                    "stream_address": stream_enc,
                    "motion_video_time": motion_time
                },
                timeout=15
            )
            await hass.async_add_executor_job(func)

        hass.async_create_task(task())

    except Exception as e:
        log.error(f"失败: {e}")

@service
def video_doorbell_small():
    entity = camera.madv_miowlv2_7227_video_doorbell
    try:
        stream_raw = getattr(entity, 'stream_address')
        motion_time = getattr(entity, 'motion_video_time')
        motion_time = re.sub(r'[^0-9]', '', motion_time)
        stream_enc = urllib.parse.quote(stream_raw)

        # 你 Mac 的地址：固定不用改
        mac_url = "http://192.168.0.136:5075/save_video"

        async def task():
            func = functools.partial(
                requests.post,
                mac_url,
                data={
                    "stream_address": stream_enc,
                    "motion_video_time": motion_time
                },
                timeout=15
            )
            await hass.async_add_executor_job(func)

        hass.async_create_task(task())

    except Exception as e:
        log.error(f"失败: {e}")