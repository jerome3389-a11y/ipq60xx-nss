'use strict';
'require view';
'require form';
'require uci';
'require fs';

/* ZWRT project page: links to the project site and this firmware's
 * repository. Static content only - no ubus calls, no UCI access.
 */

return view.extend({
	load: function() { return uci.load('zwrt'); },
	render: function() {
		var links = [
			[ _('Project site'), 'https://zwrt.us.ci',
			  _('ZWRT firmware overview, install guide and downloads') ],
			[ _('Firmware repository'), 'https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss',
			  _('Source, build workflow and documentation for this firmware') ],
			[ _('Firmware releases'), 'https://github.com/jerome3389-a11y/jdcloud-ipq6018-nss/releases',
			  _('Stable and beta downloads for this firmware') ]
		];

		var rows = links.map(function(link) {
			return E('tr', { 'class': 'tr' }, [
				E('td', { 'class': 'td left', 'style': 'width:33%' },
					E('a', {
						'href': link[1],
						'target': '_blank',
						'rel': 'noopener noreferrer'
					}, link[0])),
				E('td', { 'class': 'td left' }, link[2])
			]);
		});

		var m = new form.Map('zwrt', _('USB mode'),
			_('USB 3.0 interferes with 2.4 GHz WiFi. Default is USB 2.0; switch to USB 3.0 for faster storage transfers.'));
		var s = m.section(form.NamedSection, 'usb', 'usb');
		var o = s.option(form.ListValue, 'mode', _('USB mode'));
		o.value('usb2', 'USB 2.0');
		o.value('usb3', 'USB 3.0');
		o.default = 'usb2';
		o.onchange = function() {
			return m.save().then(function() {
				return fs.exec('/etc/init.d/usb-mode', [ 'reload' ]);
			});
		};


		m.render().then(function(formEl){
			var host = document.getElementById('zwrt-usb-form');
			if (host) host.appendChild(formEl);
		});

		return E('div', { 'class': 'cbi-map' }, [
			E('h2', {}, _('ZWRT')),
			E('div', { 'class': 'cbi-map-descr' },
				_('This router runs ZWRT, an OpenWrt firmware with NSS hardware acceleration.')),
			E('div', { 'class': 'cbi-section' }, [
				E('table', { 'class': 'table' }, rows)
			]),
			E('div', { 'id': 'zwrt-usb-form' })
		]);
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
