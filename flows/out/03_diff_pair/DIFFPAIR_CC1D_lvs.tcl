
gds read /home/user/nv_alay/alayout/flows/out/03_diff_pair/DIFFPAIR_CC1D.gds
load DIFFPAIR_CC1D
select top cell
extract path /home/user/nv_alay/alayout/flows/out/03_diff_pair
extract all
ext2spice lvs
ext2spice -p /home/user/nv_alay/alayout/flows/out/03_diff_pair -o /home/user/nv_alay/alayout/flows/out/03_diff_pair/DIFFPAIR_CC1D_lvs.spice

quit -noprompt
