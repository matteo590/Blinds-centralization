import logging
from logging.handlers import RotatingFileHandler
import blind
import paho.mqtt.client as mqtt
import os
import time
from threading import Thread

def get_logger(    
        LOG_FORMAT     = '%(asctime)s %(levelname)s [%(threadName)s] %(message)s',
        LOG_NAME       = 'log',
        LOG_FILE_DEBUG  = 'file.log',
        LOG_FILE_ERROR = 'file.err'):

    log           = logging.getLogger(LOG_NAME)
    log_formatter = logging.Formatter(LOG_FORMAT)

    # comment this to suppress console output
    """ stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(log_formatter)
    log.addHandler(stream_handler) """

    file_handler_debug = RotatingFileHandler(LOG_FILE_DEBUG, maxBytes=1_000_000, backupCount=1)
    file_handler_debug.setFormatter(log_formatter)
    file_handler_debug.setLevel(logging.DEBUG)
    log.addHandler(file_handler_debug)

    file_handler_error = RotatingFileHandler(LOG_FILE_ERROR, maxBytes=1_000_000, backupCount=1)
    file_handler_error.setFormatter(log_formatter)
    file_handler_error.setLevel(logging.ERROR)
    log.addHandler(file_handler_error)

    log.setLevel(logging.DEBUG)

    return log





AVAILABILITY_TOPIC = "mqtt-blinds/availability"

def on_connect(client, userdata, flags, reason_code, properties):
    logger.info(f"Connected to mqtt with result code {reason_code}")
    client.publish(AVAILABILITY_TOPIC, "online", retain=True)
    client.subscribe("cover/+/set")
    client.subscribe("cover/+/set_position")
    client.subscribe("homeassistant/status")

def on_message(client, userdata, msg):
    logger.info(f"received: " + msg.topic+" "+str(msg.payload))
    
    if(msg.topic=="homeassistant/status"):
        if(msg.payload==b"online"):
            def republish():
                for i in blinds_list:
                    blinds_list[i].send_config()
                time.sleep(5)
                for i in blinds_list:
                    blinds_list[i].send_state()
            Thread(target=republish, daemon=True).start()
        return
    
    parts = msg.topic.split("/")
    if len(parts) != 3:
        logger.error(f"Invalid topic {msg.topic}")
        return
    if parts[1] not in blinds_list:
        logger.error(f"Invalid blind {parts[1]}")
        return
    if parts[2] == "set":
        if msg.payload == b"OPEN":
            perc=100
        elif msg.payload == b"CLOSE":
            perc=0
        else:
            perc=-1
        blinds_list[parts[1]].set(perc)
    else:
        blinds_list[parts[1]].set(int(msg.payload))

blinds_list = {}
logger = get_logger()
mqttc = None
def main():
    global blinds_list, mqttc
    blind.Blind.setupArduino()
    
    mqttc = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2) # type: ignore
    mqttc.on_connect = on_connect
    mqttc.on_message = on_message
    mqttc.will_set(AVAILABILITY_TOPIC, "offline", retain=True)
    mqttc.connect("192.168.1.100", 1883, 60)
    mqttc.loop_start()
    
    while not mqttc.is_connected():
        pass
    
    for i in os.listdir("/var/www/mqtt-blinds/data/"):
        if(i.endswith(".json")):
            name = i[:len(i)-5]
            x = blind.Blind(name, mqttc)
            blinds_list.update({name:x}) #remove file extension
    
    for i in blinds_list:
        blinds_list[i].send_config()
    time.sleep(1)
    for i in blinds_list:
        blinds_list[i].send_state()
    
            
            


    

    
    while True:
        time.sleep(1)

try:
    main()
except Exception as e:
    logger.error(e, exc_info=True)