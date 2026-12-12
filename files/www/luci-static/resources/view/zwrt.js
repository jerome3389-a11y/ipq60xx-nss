'use strict';
'require view';

/* ZWRT project page: links to the project site and this firmware's
 * repository. Static content only - no ubus calls, no UCI access.
 */

return view.extend({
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

		return E('div', { 'class': 'cbi-map' }, [
			E('h2', {}, _('ZWRT')),
			E('div', { 'class': 'cbi-map-descr' },
				_('This router runs ZWRT, an OpenWrt firmware with NSS hardware acceleration.')),
			E('div', { 'class': 'cbi-section' }, [
				E('table', { 'class': 'table' }, rows)
			])
		]);
	},

	handleSaveApply: null,
	handleSave: null,
	handleReset: null
});
