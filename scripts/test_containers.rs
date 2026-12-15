//! Regression test for interactions between the catalogue and storage screens.
//! Use the exact release crates with the SDK test host. No game assets needed.
use mod_api::{__private::game::ClientBackendMutRefOf, ItemStack, MenuClick, MenuRef};
use mod_api::{ClientHost, ScreenView, prelude::*};
struct Client {
    screen: Option<&'static str>,
    menu: Option<MenuRef>,
    slot: Option<usize>,
    carried: Option<ItemStack>,
    source: ItemStack,
    out: Vec<i32>,
}
impl mod_api::Host for Client {
    fn backend(&self) -> Option<mod_api::BackendRef<'_>> {
        Some(mod_api::__private::backend_ref(self))
    }
}
mod_api::impl_host_areas!(Client);
impl ClientHost for Client {
    fn client_backend_mut(&mut self) -> Option<mod_api::ClientBackendMutRef<'_>> {
        Some(mod_api::ClientBackendMutRef::of(self))
    }
}
mod_api::impl_client_host_areas!(Client, except(menus, screens));
impl ScreensClientHost for Client {
    fn is_key_down(&self, _: &str) -> bool {
        false
    }
    fn current_screen(&self) -> Option<mod_api::ScreenIdentity> {
        self.screen.map(|name| mod_api::ScreenIdentity {
            id: "inventory".into(),
            menu: Some(name.into()),
        })
    }
    fn mod_screen(&self) -> Option<&str> {
        None
    }
}
impl MenusClientHost for Client {
    fn local_player(&self) -> Option<mod_api::PlayerRef> {
        None
    }
    fn screen_menu(&self) -> Option<MenuRef> {
        self.menu
    }
}
impl MenusBackend for Client {
    fn menu_carried(&self, m: MenuRef) -> Option<Option<ItemStack>> {
        assert_eq!(Some(m), self.menu);
        Some(self.carried.clone())
    }
    fn menu_slot(&self, m: MenuRef, _: usize) -> Option<Option<ItemStack>> {
        assert_eq!(Some(m), self.menu);
        Some(Some(self.source.clone()))
    }
}
impl MenusClientBackend for Client {
    fn menu_hovered_slot(&self, _: MenuRef) -> Option<usize> {
        self.slot
    }
}
impl MenusClientBackendMut for Client {
    fn menu_click_button(&mut self, m: MenuRef, b: i32) -> bool {
        assert_eq!(Some(m), self.menu);
        self.out.push(b);
        true
    }
    fn menu_click(&mut self, m: MenuRef, c: &[MenuClick]) -> bool {
        assert_eq!(Some(m), self.menu);
        let [MenuClick::Pickup { slot: Some(i), .. }] = c else {
            panic!()
        };
        self.out.push(*i as i32);
        true
    }
}
// Feed the SDK mouse hooks and simulate an authoritative cursor echo after a delay.
// The original press belongs to Horizon. Only the extra placement should reach our
// backend, exactly once, and only if the same menu is still open.
fn gestures(h: &mut Client, p: mod_api::PlayerRef) {
    // (screen, source slot, target slot, outgoing menu slot or custom button).
    // Iron Chests draws its paged slots itself. None hits a cell by coordinates.
    let mut n = 0;
    for (name, src, dst, want) in [
        ("baggage_horizon:cargo", Some(27), Some(1), 1),
        ("baggage_horizon:cargo", Some(0), Some(28), 28),
        ("iron_chests:iron_chest", Some(54), None, 1001),
        ("iron_chests:iron_chest", None, Some(56), 56),
        ("iron_chests:iron_chest", None, None, 1001),
    ] {
        for delay in [0, 1, 5, 9, 10, 12] {
            for stale in [false, true] {
                n += 1;
                h.menu = Some(mod_api::__private::game::menu_ref(p, 7, n));
                h.screen = Some(name);
                h.slot = src;
                h.carried = None;
                h.out.clear();
                let screen = |mouse| {
                    ScreenView::from(mod_api::__private::built::ScreenView {
                        id: "inventory",
                        menu: Some(name),
                        title: None,
                        rect: [0., 0., 274., 228.],
                        slots: if name.starts_with("baggage") { 63 } else { 90 },
                        mouse,
                        partial_tick: 0.,
                    })
                };
                let mut c = false;
                mod_api::dispatch_screen_mouse_button_pressed_pre(
                    h,
                    &screen([17., 30.]),
                    0,
                    0,
                    &mut c,
                );
                assert!(!c);
                if src.is_none() {
                    let mut button = None;
                    mod_api::dispatch_screen_click(h, name, &[], [17., 30.], false, &mut button);
                    assert_eq!(button, Some(1000));
                }
                h.slot = dst;
                mod_api::dispatch_screen_mouse_button_released_pre(
                    h,
                    &screen([35., 30.]),
                    0,
                    0,
                    &mut c,
                );
                assert!(!c);
                for _ in 0..delay {
                    mod_api::dispatch_client_tick_post(h);
                }
                assert!(h.out.is_empty());
                if stale {
                    h.menu = Some(mod_api::__private::game::menu_ref(p, 7, 500 + n));
                }
                h.carried = Some(h.source.clone());
                for _ in 0..13 {
                    mod_api::dispatch_client_tick_post(h);
                }
                let expected = if stale || delay >= 10 {
                    vec![]
                } else {
                    vec![want]
                };
                assert_eq!(
                    h.out, expected,
                    "{} src {:?} dst {:?} delay {} stale {}",
                    name, src, dst, delay, stale
                );
            }
        }
    }
    println!("{} joint client drag sequences passed", n);
}
impl mod_api::Backend for Client {}
impl BlockEntitiesBackend for Client {}
impl BlockStatesBackend for Client {}
impl BossBarsBackend for Client {}
impl DataMapsBackend for Client {}
impl DisplaysBackend for Client {}
impl EffectsClientBackend for Client {}
impl EntitiesBackend for Client {}
impl FluidsEnergyBackend for Client {}
impl ItemEntitiesBackend for Client {}
impl ItemsBackend for Client {}
impl KeysBackend for Client {}
impl LevelsBackend for Client {}
impl LivingBackend for Client {}
impl LivingClientBackend for Client {}
impl MerchantsBackend for Client {}
impl MinecartsBackend for Client {}
impl MobsBackend for Client {}
impl PlayersBackend for Client {}
impl PlayersClientBackend for Client {}
impl ProjectilesBackend for Client {}
impl RaidsBackend for Client {}
impl RecipesBackend for Client {}
impl mod_api::ClientBackendMut for Client {}
impl EntitiesClientBackendMut for Client {}
impl LevelsClientBackendMut for Client {}
impl PlayersClientBackendMut for Client {}
fn mods() -> Vec<mod_api::ModEntry> {
    vec![
        mod_api::ModEntry::new("baggage_horizon", baggage::hooks()),
        mod_api::ModEntry::new("jei_horizon", jei::hooks()),
        mod_api::ModEntry::new("iron_chests", iron_chests::hooks()),
    ]
}
fn main() {
    mod_api::testing::with_mods(mods().into(), || {
        mod_api::__private::part_tests::install_parts_fixture(&mods()).unwrap();
        let mut host = mod_api::testing::FakeHost::new();
        host.join(7, 42);
        let p = host.player(7).unwrap();
        let id = mod_api::Identifier::parse("minecraft:stone").unwrap();
        host.registries
            .resolve_items([
                id.clone(),
                mod_api::Identifier::parse("baggage_horizon:carrier").unwrap(),
                mod_api::Identifier::parse("iron_chests:wood_to_copper_chest_upgrade").unwrap(),
                mod_api::Identifier::parse("iron_chests:wood_to_iron_chest_upgrade").unwrap(),
                mod_api::Identifier::parse("iron_chests:copper_to_iron_chest_upgrade").unwrap(),
                mod_api::Identifier::parse("iron_chests:iron_to_gold_chest_upgrade").unwrap(),
                mod_api::Identifier::parse("iron_chests:gold_to_diamond_chest_upgrade").unwrap(),
                mod_api::Identifier::parse("iron_chests:diamond_to_crystal_chest_upgrade").unwrap(),
                mod_api::Identifier::parse("iron_chests:diamond_to_obsidian_chest_upgrade")
                    .unwrap(),
            ])
            .unwrap();
        let mut h = Client {
            screen: None,
            menu: None,
            slot: None,
            source: ItemStack::of(host.item_key(&id).unwrap()),
            carried: None,
            out: vec![],
        };

        mod_api::dispatch_client_player_logging_in(&mut h, 7, p.uuid());
        let mut layout = None;
        mod_api::dispatch_menu_screen(
            &h,
            mod_api::__private::MenuScreenCall {
                menu: "baggage_horizon:cargo",
                screen: &mut layout,
            },
        );
        assert_eq!(layout.unwrap().slots.iter().flatten().count(), 27);
        for menu in [
            "baggage_horizon:cargo",
            "iron_chests:iron_chest",
            "iron_chests:quantum_chest",
            "minecraft:generic_9x3",
        ] {
            h.screen = Some(menu);
            mod_api::dispatch_client_tick_post(&mut h);
            let screen = ScreenView::from(mod_api::__private::built::ScreenView {
                id: "inventory",
                menu: Some(menu),
                title: None,
                rect: [0., 0., 176., 166.],
                slots: 63,
                mouse: [10., 30.],
                partial_tick: 0.,
            });
            for button in [0, 1] {
                for modifiers in [0, 1] {
                    let mut canceled = false;
                    mod_api::dispatch_screen_mouse_button_pressed_pre(
                        &h,
                        &screen,
                        button,
                        modifiers,
                        &mut canceled,
                    );
                    assert!(!canceled);
                    mod_api::dispatch_screen_mouse_button_released_pre(
                        &h,
                        &screen,
                        button,
                        modifiers,
                        &mut canceled,
                    );
                    assert!(!canceled);
                }
            }
        }
        gestures(&mut h, p);
        mod_api::dispatch_client_player_logging_out(&mut h, Some(7), Some(p.uuid()));
        println!("Joint registration, cargo layout and 32 unconsumed mouse events passed");
    });
}
