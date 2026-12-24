
gds read /home/user/nv_alay/alayout/flows/out/01_single_nfet/NFET_W1_NF4.gds
load NFET_W1_NF4
select top cell
extract path /home/user/nv_alay/alayout/flows/out/01_single_nfet
extract all
ext2spice lvs
ext2spice -p /home/user/nv_alay/alayout/flows/out/01_single_nfet -o /home/user/nv_alay/alayout/flows/out/01_single_nfet/NFET_W1_NF4_lvs.spice

quit -noprompt
