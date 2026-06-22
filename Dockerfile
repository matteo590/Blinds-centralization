FROM python:3.12
COPY requirements.txt /var/www/mqtt-blinds/requirements.txt
WORKDIR /var/www/mqtt-blinds
RUN pip install -r requirements.txt
RUN  pip install --upgrade pip

CMD python3 main.py
