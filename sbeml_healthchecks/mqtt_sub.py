import paho.mqtt.client as mqtt

def on_connect(client, userdata, flags, rc):
    print("Connected with result code "+str(rc))
    client.subscribe("SBEML/01/")

def on_message(client, userdata, msg):
    print(msg.topic+" "+str(msg.payload))

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message
# client.username_pw_set(username="katomaran",password="KatoTest")
# client.connect("68.183.247.103", 15000)
client.username_pw_set(username="6384037102",password="katomaran2015$")
client.connect("159.65.152.75", 1883)
client.loop_forever()
