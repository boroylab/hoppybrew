/** A dropdown menu that is always open, whose entries are plain buttons. */
const slot = { template: '<div><slot /></div>' }

export const MENU_STUBS = {
  DropdownMenu: slot,
  DropdownMenuTrigger: slot,
  DropdownMenuContent: slot,
  DropdownMenuItem: { emits: ['select'], template: '<button class="menu-item" @click="$emit(\'select\')"><slot /></button>' },
  DropdownMenuSeparator: true,
}
