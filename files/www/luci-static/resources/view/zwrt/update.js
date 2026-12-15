	'use strict';
'require view';
'require fs';
'require ui';

var REPO = 'jerome3389-a11y/ipq60xx-nss';
var CAN_FLASH = true;

return view.extend({
	render: function() {
		var channel = E('select', { 'class': 'cbi-input-select' }, [
			E('option', { 'value': 'stable', 'selected': 'selected' }, [ _('Stable') ]),
			E('option', { 'value': 'beta' }, [ _('Beta') ])
		]);
		var status = E('div', [ _('Press Check for updates.') ]);
		var asset = null;

		function check() {
			status.textContent = _('Checking for updates...');
			asset = null;
			var url = channel.value == 'beta'
				? 'https://api.github.com/repos/' + REPO + '/releases?per_page=10'
				: 'https://api.github.com/repos/' + REPO + '/releases/latest';
			fetch(url).then(function(r) { if (!r.ok) throw new Error(r.status); return r.json(); })
			.then(function(data) {
				var rel = Array.isArray(data) ? data.filter(function(x) { return x.prerelease; }).sort(function(a, b) { return new Date(b.published_at) - new Date(a.published_at); })[0] : data;
				if (!rel) { status.textContent = _('No release found.'); return; }
				return fs.read('/tmp/sysinfo/board_name').catch(function() { return ''; }).then(function(board) {
					board = board.trim().split(',').pop();
					var want = CAN_FLASH ? 'sysupgrade' : 'factory';
					asset = (rel.assets || []).filter(function(a) {
						return a.name.indexOf(want) >= 0 && (a.name.toLowerCase().indexOf(board) >= 0 || board == '');
					})[0] || null;
					status.innerHTML = '';
					status.appendChild(E('p', [ E('a', { 'href': rel.html_url, 'target': '_blank', 'rel': 'noopener' }, [ rel.tag_name ]) ]));
					if (rel.body) status.appendChild(E('pre', { 'style': 'white-space:pre-wrap' }, [ rel.body ]));
					status.appendChild(E('p', [ asset ? asset.name : _('No matching image for this device.') ]));
				});
			}).catch(function() { status.textContent = _('Update check failed.'); });
		}

		function update() {
			if (!asset) { ui.addNotification(null, E('p', _('Check for updates first.'))); return; }
			if (!CAN_FLASH) { window.open(asset.browser_download_url, '_blank'); return; }
			ui.showModal(_('Firmware Update'), [
				E('p', _('Download and flash %s? The device will reboot.').format(asset.name)),
				E('div', { 'class': 'right' }, [
					E('button', { 'class': 'btn', 'click': ui.hideModal }, [ _('Cancel') ]),
					' ',
					E('button', { 'class': 'btn cbi-button-action important', 'click': function() {
						ui.hideModal();
						status.textContent = _('Downloading...');
						fs.exec('/usr/bin/wget', [ '-O', '/tmp/firmware.bin', asset.browser_download_url ])
						.then(function(res) {
							if (res.code != 0) throw new Error('download');
							status.textContent = _('Flashing, do not power off...');
							return fs.exec('/sbin/sysupgrade', [ '-v', '/tmp/firmware.bin' ]);
						}).catch(function() { status.textContent = _('Update failed.'); });
					} }, [ _('Update now') ])
				])
			]);
		}

		return E('div', [
			E('h2', [ _('Firmware Update') ]),
			E('p', [ _('Channel'), ' ', channel, ' ',
				E('button', { 'class': 'btn cbi-button-action', 'click': check }, [ _('Check for updates') ]), ' ',
				E('button', { 'class': 'btn cbi-button-action important', 'click': update }, [ CAN_FLASH ? _('Update now') : _('Download') ])
			]),
			status
		]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
