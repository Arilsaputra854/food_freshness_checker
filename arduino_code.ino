/*
 * Food Freshness Checker - Arduino Firmware
 * Format Output: T:[Suhu]|G:[Gas]
 * Contoh: T:28.5|G:450
 */

#include <OneWire.h>
#include <DallasTemperature.h>

// Pin Configuration
#define ONE_WIRE_BUS 2    // Pin Data DS18B20 (Suhu)
#define GAS_SENSOR_PIN A0 // Pin Analog MQ Sensor (Gas)

// Setup DS18B20
OneWire oneWire(ONE_WIRE_BUS);
DallasTemperature sensors(&oneWire);

void setup() {
  Serial.begin(9600);
  sensors.begin();
  
  // Tunggu Serial siap
  while (!Serial) { ; }
}

void loop() {
  // 1. Baca Suhu
  sensors.requestTemperatures(); 
  float temperature = sensors.getTempCByIndex(0);
  
  // 2. Baca Gas
  int gasValue = analogRead(GAS_SENSOR_PIN);
  
  // 3. Kirim ke Serial dengan Format T:XX.X|G:XXX
  // Format ini wajib agar dashboard Python bisa membaca datanya
  Serial.print("T:");
  Serial.print(temperature, 1); // 1 angka di belakang koma
  Serial.print("|G:");
  Serial.println(gasValue);
  
  // Delay 1 detik untuk kestabilan pembacaan
  delay(1000);
}

/*
 * SKEMA KONEKSI:
 * 1. DS18B20 (Suhu):
 *    - VCC -> 5V
 *    - GND -> GND
 *    - DATA -> Pin 2 (Gunakan resistor 4.7k ohm antara DATA dan VCC)
 * 
 * 2. MQ Sensor (Gas):
 *    - VCC -> 5V
 *    - GND -> GND
 *    - A0  -> Pin A0
 */
