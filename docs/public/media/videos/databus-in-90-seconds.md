# Databús in 90 seconds

You are waiting at the stop. Is your bus coming, or did you miss it?

## Two kinds of answer

A timetable says when a bus should come. A live feed says where it is now.

## Databús

Databús makes those live feeds for a transit agency.

## First, a run

It begins with a run. One vehicle and one operator, serving one trip.

## The bus reports

The bus sends its position. A message broker passes it to the realtime engine.

## The message is checked

The engine checks the message, and keeps the latest position in live memory.

## What the engine works out

It finds the bus on its route and its next stop. With a trained model, it also predicts arrivals.

## The feeds are written

Another worker, the schedule engine, turns that live state into feed files.

## A new feed

It writes the live feeds again every 15 seconds.

## To the rider

Trip planners and apps read the feeds. Now your phone can show where the bus is.

## For the agency

Dispatchers manage runs through the API. A database keeps the record.

## Databús

Read more at databus dot simovilab dot org.
