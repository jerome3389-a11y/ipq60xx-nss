'use strict';
'require view';

return view.extend({
	render: function() {
		var cell = E('div', [ _('Checking for updates...') ]);
		fetch('https://api.github.com/repos/jerome3389-a11y/ipq60xx-nss/releases/latest')
		.then(function(r) { if (!r.ok) throw new Error(r.status); return r.json(); })
		.then(function(rel) {
			cell.innerHTML = '';
			cell.appendChild(E('p', [ E('a', { 'href': rel.html_url, 'target': '_blank', 'rel': 'noopener' }, [ _('Latest stable: ') + rel.tag_name ]) ]));
			if (rel.body)
				cell.appendChild(E('pre', { 'style': 'white-space:pre-wrap' }, [ rel.body ]));
		}).catch(function() {
			cell.textContent = _('Update check failed.');
		});
		return E('div', [ E('h2', [ _('Firmware Update') ]), cell ]);
	},
	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
