import csv
import os

from flask import Flask, jsonify, request

FILENAME = 'data/master.csv'
FIELDNAMES = ['id', 'name', 'status']

# When TABLE_NAME is set (on AWS Lambda), entries live in DynamoDB.
# Otherwise (local runs, docker compose) they live in data/master.csv.
TABLE_NAME = os.environ.get('TABLE_NAME')
COUNTER_TABLE_NAME = os.environ.get('COUNTER_TABLE_NAME')

app = Flask(__name__)


#-------------------------------------------------------------------- CSV storage (local)
class CsvStore:
	def __init__(self, file=FILENAME):
		self.file = file

	def _read(self):
		with open(self.file, 'r', newline='') as csvfile:
			return list(csv.DictReader(csvfile))

	def _write_all(self, entries):
		with open(self.file, 'w', newline='') as csvfile:
			writer = csv.DictWriter(csvfile, fieldnames=FIELDNAMES)
			writer.writeheader()
			writer.writerows(entries)

	def list(self):
		return self._read()

	def get(self, entry_id):
		for entry in self._read():
			if entry.get('id') == str(entry_id):
				return entry
		return None

	def create(self, name, status):
		entries = self._read()
		max_id = max(
			(int(e['id']) for e in entries if e.get('id') and e['id'].isdigit()),
			default=0,
		)
		new_entry = {'id': str(max_id + 1), 'name': name, 'status': status}
		with open(self.file, 'a', newline='') as csvfile:
			csv.DictWriter(csvfile, fieldnames=FIELDNAMES).writerow(new_entry)
		return new_entry

	def update(self, entry_id, changes):
		entries = self._read()
		for entry in entries:
			if entry.get('id') == str(entry_id):
				entry.update(changes)
				self._write_all(entries)
				return entry
		return None

	def delete(self, entry_id):
		entries = self._read()
		remaining = [e for e in entries if e.get('id') != str(entry_id)]
		if len(remaining) == len(entries):
			return False
		self._write_all(remaining)
		return True


#-------------------------------------------------------------------- DynamoDB storage (AWS)
class DynamoStore:
	def __init__(self, table_name, counter_table_name):
		import boto3

		dynamodb = boto3.resource('dynamodb')
		self.table = dynamodb.Table(table_name)
		self.counters = dynamodb.Table(counter_table_name)
		self.errors = self.table.meta.client.exceptions

	@staticmethod
	def _clean(item):
		return {k: item[k] for k in FIELDNAMES if k in item}

	def list(self):
		items, kwargs = [], {}
		while True:
			page = self.table.scan(**kwargs)
			items.extend(page.get('Items', []))
			if 'LastEvaluatedKey' not in page:
				break
			kwargs['ExclusiveStartKey'] = page['LastEvaluatedKey']
		items.sort(key=lambda e: int(e['id']) if e['id'].isdigit() else 0)
		return [self._clean(e) for e in items]

	def get(self, entry_id):
		item = self.table.get_item(Key={'id': str(entry_id)}).get('Item')
		return self._clean(item) if item else None

	def _next_id(self):
		# Atomic counter: two requests at the same moment can never get the same id.
		result = self.counters.update_item(
			Key={'name': 'entries'},
			UpdateExpression='ADD next_id :one',
			ExpressionAttributeValues={':one': 1},
			ReturnValues='UPDATED_NEW',
		)
		return str(int(result['Attributes']['next_id']))

	def create(self, name, status):
		new_entry = {'id': self._next_id(), 'name': name, 'status': status}
		self.table.put_item(Item=new_entry)
		return new_entry

	def update(self, entry_id, changes):
		names = {f'#{k}': k for k in changes}
		values = {f':{k}': v for k, v in changes.items()}
		try:
			result = self.table.update_item(
				Key={'id': str(entry_id)},
				UpdateExpression='SET ' + ', '.join(f'#{k} = :{k}' for k in changes),
				ConditionExpression='attribute_exists(id)',
				ExpressionAttributeNames=names,
				ExpressionAttributeValues=values,
				ReturnValues='ALL_NEW',
			)
		except self.errors.ConditionalCheckFailedException:
			return None
		return self._clean(result['Attributes'])

	def delete(self, entry_id):
		try:
			self.table.delete_item(
				Key={'id': str(entry_id)},
				ConditionExpression='attribute_exists(id)',
			)
		except self.errors.ConditionalCheckFailedException:
			return False
		return True


store = DynamoStore(TABLE_NAME, COUNTER_TABLE_NAME) if TABLE_NAME else CsvStore()


#-------------------------------------------------------------------- GET requests
@app.get('/entries')
def list_entries():
	return jsonify(store.list())

@app.get('/entries/<int:entry_id>')
def get_entry(entry_id):
	entry = store.get(entry_id)
	if entry is None:
		return jsonify({'error': 'Entry not found'}), 404
	return jsonify(entry)

#-------------------------------------------------------------------- POST requests
@app.post('/entries')
def add_entry():
	data = request.get_json(silent=True)
	if not data:
		return jsonify({'error': 'No JSON data provided'}), 400

	name = data.get('name')
	status = data.get('status')
	if not name or not status:
		return jsonify({'error': 'Both "name" and "status" are required'}), 400

	return jsonify(store.create(str(name), str(status))), 201

#-------------------------------------------------------------------- PUT requests
@app.put('/entries/<int:entry_id>')
def update_entry(entry_id):
	data = request.get_json(silent=True)
	if not data:
		return jsonify({'error': 'No JSON data provided'}), 400

	name = data.get('name')
	status = data.get('status')
	if not name and not status:
		return jsonify({'error': 'At least one of "name" or "status" is required'}), 400

	changes = {}
	if name:
		changes['name'] = str(name)
	if status:
		changes['status'] = str(status)

	updated = store.update(entry_id, changes)
	if not updated:
		return jsonify({'error': 'Entry not found'}), 404
	return jsonify(updated), 200

#-------------------------------------------------------------------- DELETE requests
@app.delete('/entries/<int:entry_id>')
def delete_entry(entry_id):
	if not store.delete(entry_id):
		return jsonify({'error': 'Entry not found'}), 404
	return jsonify({'message': f'Entry {entry_id} deleted successfully'}), 200


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8000)
