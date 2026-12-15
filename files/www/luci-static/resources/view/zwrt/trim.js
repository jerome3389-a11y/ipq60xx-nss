'use strict';
'require view';
'require fs';
'require ui';

return view.extend({
	render: function() {
		var status = E('div', [ _('Press Detect to check non-critical services.') ]);
		var table = E('div');

		function boxes() {
			return Array.prototype.slice.call(table.querySelectorAll('input[type=checkbox]'));
		}
		function selected() {
			return boxes().filter(function(cb) { return cb.checked; })
				.map(function(cb) { return cb.value; });
		}

		function act(action, names) {
			if (!names.length) { ui.addNotification(null, E('p', _('Nothing selected.'))); return; }
			status.textContent = _('Working...');
			fs.exec('/usr/sbin/zwrt-trim', [ action ].concat(names)).then(function(res) {
				status.textContent = (res.stdout || '').trim().split('\n').join('; ');
				detect();
			}).catch(function() { status.textContent = _('Failed.'); });
		}

		function detect() {
			status.textContent = _('Detecting...');
			fs.exec('/usr/sbin/zwrt-trim', [ 'list' ]).then(function(res) {
				var rows = (res.stdout || '').trim().split('\n').filter(Boolean).map(function(line) {
					var p = line.split('|');
					var unused = p[3] == 'unused';
					return E('tr', [
						E('td', [ E('input', { 'type': 'checkbox', 'value': p[0], 'checked': unused ? 'checked' : null }) ]),
						E('td', [ p[0] ]),
						E('td', [ p[1] ]),
						E('td', [ p[2] ]),
						E('td', [ p[3] ]),
						E('td', [ p[4] || '' ]),
						E('td', [
							E('button', { 'class': 'btn cbi-button-negative', 'click': function() { act('disable', [ p[0] ]); } }, [ _('Disable') ]), ' ',
							E('button', { 'class': 'btn cbi-button-positive', 'click': function() { act('enable', [ p[0] ]); } }, [ _('Enable') ])
						])
					]);
				});
				table.innerHTML = '';
				table.appendChild(E('table', { 'class': 'table' }, [
					E('tr', { 'class': 'tr table-titles' }, [
						E('th', [ '' ]), E('th', [ _('Service') ]), E('th', [ _('Boot') ]),
						E('th', [ _('Running') ]), E('th', [ _('Verdict') ]), E('th', [ _('Reason') ]),
						E('th', [ _('Action') ])
					])
				].concat(rows)));
				status.textContent = _('Unused services are pre-selected. Adjust the checkboxes freely before applying; critical services are never listed.');
			}).catch(function() { status.textContent = _('Detection failed.'); });
		}

		return E('div', [
			E('h2', [ _('Service Trim') ]),
			E('p', [ _('Detect non-critical services that are not in use and disable them. The detected list is editable: change any checkbox, or disable/enable a single service from its row. Re-enable any of them here at any time.') ]),
			E('p', [ _('How to use: if you do not know which software a feature needs, select all and Enable selected so everything runs. Configure the feature you want and confirm it works, then come back here, Detect again, and Optimize: what the feature actually uses now shows as used, and the rest can be disabled safely.') ]),
			E('div', [
				E('button', { 'class': 'btn cbi-button-action', 'click': detect }, [ _('Detect') ]), ' ',
				E('button', { 'class': 'btn', 'click': function() { boxes().forEach(function(cb) { cb.checked = true; }); } }, [ _('Select all') ]), ' ',
				E('button', { 'class': 'btn', 'click': function() { boxes().forEach(function(cb) { cb.checked = false; }); } }, [ _('Select none') ]), ' ',
				E('button', { 'class': 'btn cbi-button-negative', 'click': function() { act('disable', selected()); } }, [ _('Disable selected') ]), ' ',
				E('button', { 'class': 'btn cbi-button-positive', 'click': function() { act('enable', selected()); } }, [ _('Enable selected') ])
			]),
			E('br'), status, E('br'), table
		]);
	}
});
