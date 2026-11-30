# External authentication: LDAP and SAML verification (0.17.0, D-094)

SUNavigator reads the roles of a scheduled-search owner from Splunk's user record. When the owner signs in through
LDAP or SAML, those roles come from a group mapping, and the readiness findings say so (D-094). This page records what
was checked on a throwaway Splunk instance, how to repeat the checks, and what is still unverified.

## 1. What was verified

| Item | Result |
| --- | --- |
| Splunk Enterprise | 10.6.2.5, standalone, a throwaway instance in its own directory on the build VM, 30 Nov 2026. Non-default ports (management 18089, web 18000, KV Store 18191, IPC broker 18194). Not the validated search head cluster (D-089). |
| LDAP directory | OpenLDAP `slapd` 2.6.10 (Ubuntu package) with the `back_mdb` module, three users and two `groupOfNames` groups. |
| LDAP sign-in | `alice`, `bob` and `carol` sign in through the Splunk LDAP strategy. `authentication/users` reports `type` `LDAP` for each. |
| LDAP role mapping | `splunk-admins` maps to `admin` (alice). `splunk-analysts` maps to `ucm_viewer` and `user` (bob, carol). |
| SAML identity provider | Keycloak 26.1.0 (dev mode, own realm `sunlab`), a SAML 2.0 client for Splunk, the same two groups mapped to roles through a `role` attribute. |
| SAML sign-in | The browser-style flow ran end to end for `alice`, `bob` and `carol`: the Splunk login page posts an AuthnRequest, the IdP login form accepts the password, the IdP posts a signed response to Splunk's assertion consumer service, and Splunk creates the user. |
| SAML role mapping | `admin` for alice, `ucm_viewer` and `user` for bob and carol, all with `type` `SAML` and the username `<name>@sun.lab` (the NameID is the email address). |
| Recorded reads | Kept on the build VM, outside the repository, as `ldap_reads.json` and `saml_reads.json` for 30 Nov 2026 (usernames, types, roles, real names, emails; no passwords, tokens or cookies). |

The principal reader in SUNavigator (`readiness/principal.py`) reads the same `type` and `roles` fields. For an LDAP or
SAML owner the index-access finding now says that the grant belongs in the group mapping (D-094). The unit tests
`test_auth_type_comes_from_the_user_record` and `test_external_roles_say_the_mapping_is_the_fix` cover that wording.
The reader was not run against a live SAML owner.

## 2. What was not verified

- **Search head cluster.** Role mapping and the authentication settings were set on one standalone instance. Whether a
  SAML certificate or LDAP strategy replicates to the other members of a cluster was not tested. The Splunk notes
  on replicated IdP certificates (`replicateCertificates`) apply to a cluster.
- **Signed requests and encryption.** The SAML client accepts unsigned AuthnRequests (`signAuthnRequest = 0`). Signed
  requests, encrypted assertions, single logout, IdP-initiated sign-in and attribute queries were not exercised.
- **HTTPS.** Both the Splunk web interface and Keycloak ran over plain HTTP on 127.0.0.1, so the Keycloak session
  cookies (marked `Secure`) had to be accepted for localhost. Production must use HTTPS. The lab left
  `sslVerifyServerCert` at its default (false); Splunk logs a warning for it on every SAML request.
- **Other identity providers.** Only Keycloak 26.1.0 was used. pysaml2 was not used as a second implementation.
  Active Directory, Entra ID, Okta and AD FS were not tested.
- **Splunk Cloud.** Out of scope (D-078).

## 3. Runbook: LDAP on a lab instance

Run these on a throwaway instance only. Keep every password in a mode 600 file and turn shell tracing off while you
handle it.

1. Install the directory. On Ubuntu: `sudo apt install slapd ldap-utils`, then load a standalone configuration
   with the `mdb` backend. The configuration needs `modulepath /usr/lib/ldap` and `moduleload back_mdb.so`, or
   `slapd` reports the `mdb` backend as unknown.
2. Load the base entries: the organisation (`dc=sun,dc=lab`), `ou=people`, `ou=groups`, three `inetOrgPerson`
   users with `mail` set, and two `groupOfNames` groups whose `member` values are the users' DNs. Hash passwords with
   `slappasswd` and paste only the hash.
3. Check the directory from the Splunk host before touching Splunk:
   `ldapsearch -x -H ldap://127.0.0.1:3389 -D cn=admin,dc=sun,dc=lab -W -b ou=people,dc=sun,dc=lab "(uid=alice)" dn`.
4. Configure the Splunk LDAP strategy (`authentication.conf`, stanza `[<name>]`): `host`, `port`, `bindDN`,
   `bindDNpassword` (Splunk encrypts it on write), `userBaseDN`, `userNameAttribute = uid`, `userSearchFilter =
   (objectClass=inetOrgPerson)`, `groupBaseDN`, `groupMemberAttribute = member`, `groupNameAttribute = cn`,
   `groupBaseFilter = (objectClass=groupOfNames)`, `emailAttribute = mail`, `realNameAttribute = cn`. Set
   `[authentication] authType = LDAP` and `authSettings = <name>`.
5. Map groups to roles in `[roleMap_<name>]`, one line per role with the group names separated by semicolons:
   `admin = splunk-admins`, `ucm_viewer = splunk-analysts`, `user = splunk-analysts`.
6. Restart Splunk (`POST services/server/control/restart` or `splunk restart`), then read each user's sign-in
   context as that user: `GET services/authentication/current-context` with the user's password. Expect HTTP 200 and
   the roles from step 5.
7. As the local admin, read `services/authentication/users` and check `type` is `LDAP` and `roles` matches.
8. Record the reads (usernames, types, roles, no passwords) with the date and the Splunk version.

## 4. Checklist: SAML on a lab instance

Use this list for SAML against any identity provider. The steps below are what worked with Keycloak 26.1.0.

- [ ] Choose the Splunk service provider values before the identity provider is configured: the entity ID (Splunk's
  `entityId`), the assertion consumer service URL `<fqdn>/saml/acs` and the web port (`redirectPort`). Keycloak
  needs the entity ID as the client ID and the assertion consumer URL as a valid redirect URI.
- [ ] Identity provider: a realm and a SAML client for Splunk. If Splunk does not sign its requests
  (`signAuthnRequest = 0`), turn off the client's requirement that requests are signed. Keycloak requires this by
  default and rejects an unsigned AuthnRequest with `invalid_signature`.
- [ ] Attributes: a `role` attribute with one value per group the user is in (group membership mapper, full path
  off), `mail` and `realName`. Splunk reads them through `[authenticationResponseAttrMap_SAML]`.
- [ ] Certificate: export the identity provider signing certificate from its SAML descriptor to a PEM file and point
  `idpCertPath` at it. Keycloak's descriptor is at `<realm>/protocol/saml/descriptor`.
- [ ] Splunk `authentication.conf`, stanza `[<name>]`: `authType = SAML`, `fqdn`, `redirectPort`, `idpSSOUrl`,
  `idpCertPath`, `entityId`, `issuerId` (the identity provider's entity ID), `signAuthnRequest = 0`,
  `signedAssertion = 1`, `nameIdFormat`, and `inboundSignatureAlgorithm` and `inboundDigestMethod` with the values
  Splunk recommends, which avoids a warning in `splunkd.log`.
- [ ] Role map: the stanza must be named `[roleMap_SAML]`, not `[roleMap_<name>]`. With another name Splunk logs
  `Could not find role mapping 'roleMap_SAML'` and every user gets no role. Set `[authentication] authSettings =
  <name>` and `authType = SAML`.
- [ ] Sign-in: open the Splunk login page, follow the identity provider form and check that Splunk creates the user
  with `type` `SAML`. The first attempt can fail with a 400 from the identity provider or a
  `samlstatus` on Splunk's account status page. Read `splunkd.log` (`UiSAML`, `SAMLConfig`, `UserManager`) and the
  identity provider's log before changing anything else.
- [ ] Read back: as the local admin, `services/authentication/users` shows each SAML user with `type` `SAML` and the
  mapped roles. As each user, `services/authentication/current-context` returns the same roles.
- [ ] Clean up after the test: restore the previous `authType` (or the local admin only), stop the identity
  provider and delete its data directory.

## 5. Problems found on the way

- Splunk looks up the SAML role map by the fixed name `roleMap_SAML`. The LDAP map is named after its
  authentication stanza; the SAML map is not.
- LDAP group mapping is in `authentication.conf` for this path. The `admin/LDAP-groups` REST endpoint takes a
  `<authSettings>,<group>` key and one role per entry, which is easy to get wrong.
- Only one `authType` is active at a time. The lab switched from LDAP to SAML for this test; the LDAP stanza was
  kept in the file and the recorded LDAP reads were taken before the switch.

## 6. Owner questions

- Which identity provider and which Splunk version run in production, and is SAML or LDAP the sign-in method for the
  scheduled-search owner? A `ucm_scheduler` account that signs in externally needs its role granted through the
  group mapping, and SUNavigator now says so.
- Do you want the SAML path validated on a search head cluster with an HTTPS identity provider before the 0.17.0
  announcement, or is a standalone check enough for this release?
