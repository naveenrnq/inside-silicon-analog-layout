
gds read /home/user/nv_alay/alayout/flows/out/02_current_mirror/NMIRROR3.gds
load NMIRROR3
select top cell
extract path /home/user/nv_alay/alayout/flows/out/02_current_mirror
extract all
ext2spice lvs
ext2spice -p /home/user/nv_alay/alayout/flows/out/02_current_mirror -o /home/user/nv_alay/alayout/flows/out/02_current_mirror/NMIRROR3_lvs.spice

quit -noprompt
