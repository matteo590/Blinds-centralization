import pyfirmata2
import os
import json
import logging
import time
from threading import Lock,current_thread,enumerate,Thread
import paho.mqtt.client as mqtt


DATA_DIRECTORY = "/var/www/mqtt-blinds/data/"
logger = logging.getLogger("log")

class Blind:
    __PORT = pyfirmata2
    __board = pyfirmata2
    __mutex = Lock()
    mqttc = ""

    @staticmethod
    def setupArduino():
        logger.debug("ArduinoSetup")
        port = os.environ.get("MEGA_PORT", "/tmp/ttyMEGA")
        last_err = None
        for attempt in range(5):
            try:
                logger.info(f"Connessione al Mega ({port}), tentativo {attempt+1}")
                Blind.__PORT = port
                Blind.__board = pyfirmata2.ArduinoMega(port)
                logger.debug(f"Detected port:{Blind.__board.name}")
                break
            except Exception as e:
                last_err = e
                logger.error(f"Tentativo {attempt+1} fallito: {e}")
                time.sleep(3)
        else:
            logger.error(f"Impossibile connettersi al Mega: {last_err}")
            raise last_err

        logger.info("Serial opened, turning on relays boards")
        for i in range(35,52):
            Blind.__board.digital[i].write(True)
        Blind.__board.digital[52].write(True)
        Blind.__board.digital[53].write(True)
        logger.info("Arduino setted up")
    


    def __load_json(self):
        file = os.path.join(DATA_DIRECTORY,self.name + ".json")
        data=None
        try:
            f= open(file,"r")
            data = json.loads(f.read())
            f.close()
        except Exception as e:
            logger.error(f"Error in reading json file:{e}")
        logger.debug(f"json: {data}")
        self.data = data
        
        
    def __save_json(self):
        file = os.path.join(DATA_DIRECTORY,self.name + ".json")
        try:
            f = open(file,"w")
            f.write(json.dumps(self.data))
            f.close()
        except Exception as e:
            logger.error(f"Error in writing json file:{e}")
    
    
    def __setPin(self,pin,state):
        try:
            s = str(pin) + ":" + str(state) + "\n"
            logger.debug(f"Sending to arduino...: {s}")
            logger.debug(f"Waiting for mutex")
            Blind.__mutex.acquire()
            Blind.__board.digital[pin].write(state)
            time.sleep(.2)
            Blind.__mutex.release()

            logger.info(f"Command sended: {s}")
        except Exception as e:
            logger.critical(f"Exception in serial: {e}")
            Blind.__mutex.release()
            return 1
            
    
    def __move(self,target,action):
        current_thread().name = self.name
        config = self.loadConfig()
        self.stop=False #make sure to start moving
        logger.info(f"moving: {action} to {target}")
        self.__load_json()
        
        #calculate parameters
        pos = int(self.data["perc"])
        delta_step = abs(pos-int(target))
        step_time = (int(self.data["time"]) / 1000 - 0.2) / 100
        
        logger.debug(f"delta_step:{delta_step} step_time: {step_time} pos:{pos} target{target}")
        pin = 0
        if action == "open":
            pin = int(self.data["pin_open"])
        elif action=="close":
            pin = int(self.data["pin_close"])
        else:
            logger.error(f"move: invalid key {action}")
            return

        logger.debug("activating relay")
        if(self.__setPin(pin,0)): #excite relay
            return
        t1 = time.time()
        i = 0
        
        while(abs(i)<int(delta_step)):
            st = time.time()
            
            if action == "open":
                i+=1
            elif action == "close":
                i=i-1 #i goes negative
            
            if self.stop==True:
                break
            
            logger.debug(f"elapsed: {time.time()-t1} step_taken:{i}")
            Blind.mqttc.publish(config["position_topic"], pos+i)
            time.sleep(step_time-(time.time()-st))#wait step time
            
        
        #deexcite relay
        logger.debug("deactivating relay")
        self.__setPin(pin,1)
        #update position in file
        self.data["perc"]=str(pos+i)
        self.__save_json()
        
        if(action=="open"):
            s="open"
        else:
            s="closed"
            
        logger.info(f"Finale pos:{pos+i}")
        Blind.mqttc.publish(config["state_topic"], s)
        Blind.mqttc.publish(config["position_topic"], pos+i)
        
        #reset permission
        self.stop=False
    
    def set(self,target):
        self.__load_json()
        config = self.loadConfig()
        logger.debug(f"Threads active: {enumerate()}")
        try:
            cur_pos = int(self.data["perc"])
            logger.debug(f"{self.name} target: {target} cur_pos: {cur_pos}")
            if(int(target)==-1):
                logger.info(f"stop")
                self.stop=True
                return
            
            for thread in enumerate():
                if thread.name==self.name:
                    logger.error(f"{self.name} Ignoring command: Already moving")
                    logger.debug(f"{enumerate()}\n \n{thread.name}")
                    return
            
            if(int(target)>cur_pos):
                logger.info(f"{self.name} opening")
                Blind.mqttc.publish(config["state_topic"], "opening")
                Thread(target=self.__move,args=[target,"open"]).start()
                

            elif(int(target)<cur_pos):
                logger.info(f"{self.name} closing")
                Blind.mqttc.publish(config["state_topic"], "closing")
                Thread(target=self.__move,args=[target,"close"]).start()
            else:
                return
                
        except Exception as e:
            logger.error(f"ERROR IN BLINDS: {e}")
    def loadConfig(self):
        config = ""
        with open("/var/www/mqtt-blinds/blind_config.json", "r") as f:
            text = f.read()
            j = json.loads(text)
            config = json.dumps(j)
            f.close()
        config = config.replace("NAME",self.name)
        return json.loads(config)
    
    
    def send_config(self):
        config = self.loadConfig()
        logger.info(f"{self.name} config pubblished on: homeassistant/cover/{self.name}/config")
        Blind.mqttc.publish(f"homeassistant/cover/{self.name}/config", json.dumps(config))
        
    def send_state(self):
        self.__load_json()
        config = self.loadConfig()
        logger.info(f"{self.name} sending data:{self.data['perc']}")
        Blind.mqttc.publish(config["position_topic"], self.data["perc"])
        Blind.mqttc.publish(config["state_topic"], "open" if int(self.data["perc"])!=0 else "closed")
        
        
        
    def __init__(self, name, mqtt):
        self.name = name
        self.data = {}
        self.stop=False
        Blind.mqttc = mqtt
    def __str__(self):
        return self.name
    