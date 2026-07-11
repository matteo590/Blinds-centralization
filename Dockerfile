FROM python:3.12
WORKDIR /var/www/mqtt-blinds

# socat + pip aggiornato prima delle dipendenze
RUN apt-get update && apt-get install -y socat && rm -rf /var/lib/apt/lists/*
RUN pip install --upgrade pip

COPY requirements.txt /var/www/mqtt-blinds/requirements.txt
RUN pip install -r requirements.txt

COPY entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh
ENTRYPOINT ["/entrypoint.sh"]